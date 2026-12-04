package com.captainq.coach.auth;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseCookie;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.stereotype.Component;

import javax.crypto.Mac;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

/**
 * 로그인 쿠키 = 서명한 JWT (HS256). 서버가 여러 대여도 같은 AUTH_JWT_SECRET이면 어느 서버든 읽음 (세션 저장소 필요 없음, 12/2 인서 님)
 * 쿠키에 사용자의 판(users.token_version)을 ver로 넣음. 필터가 요청마다 지금 판과 비교해 탈퇴·비밀번호 변경 뒤의 옛 쿠키를 거절 (#371 리뷰)
 * 쿠키는 HttpOnly(자바스크립트가 못 읽음)·SameSite=Lax(다른 사이트의 POST에는 안 실림)·Secure(배포 https)
 */
@Slf4j
@Component
public class AuthTokenService {

    private static final String ISSUER = "captainq";
    private static final String PROVIDER_CLAIM = "provider";
    private static final String VERSION_CLAIM = "ver";
    private static final int MIN_SECRET_BYTES = 32; // HS256은 256비트 이상 키가 필요

    private final AuthProperties properties;
    private final SecretKey key;
    private final JwtEncoder encoder;
    private final JwtDecoder decoder;

    @Autowired
    public AuthTokenService(AuthProperties properties, @Value("${storage.s3.enabled:false}") boolean deployed) {
        this.properties = properties;
        if (deployed && (properties.jwtSecret() == null || properties.jwtSecret().isBlank())) {
            // 배포(S3 사용)에서 비밀 값이 빠지면 재시작마다 모두 로그아웃되고 서버끼리 쿠키를 못 읽음 → 켜지 않음 (#204 리뷰)
            throw new IllegalStateException("배포(storage.s3.enabled=true)에서는 AUTH_JWT_SECRET이 꼭 있어야 해요");
        }
        this.key = new SecretKeySpec(secretBytes(properties.jwtSecret()), "HmacSHA256");
        this.encoder = NimbusJwtEncoder.withSecretKey(key).build();
        this.decoder = NimbusJwtDecoder.withSecretKey(key).macAlgorithm(MacAlgorithm.HS256).build();
    }

    private static byte[] secretBytes(String secret) {
        if (secret == null || secret.isBlank()) {
            log.warn("AUTH_JWT_SECRET이 없어 임시 키를 만들었어요. 서버를 다시 켜면 모두 로그아웃되고, 서버가 여러 대면 서로의 쿠키를 못 읽어요");
            byte[] random = new byte[MIN_SECRET_BYTES];
            new SecureRandom().nextBytes(random);
            return random;
        }
        byte[] bytes = secret.getBytes(StandardCharsets.UTF_8);
        if (bytes.length < MIN_SECRET_BYTES) {
            throw new IllegalStateException("AUTH_JWT_SECRET은 32바이트 이상이어야 해요 (예: openssl rand -base64 48)");
        }
        return bytes;
    }

    public String issue(long userId, AuthProvider provider, int version) {
        return issue(userId, provider, version, Instant.now());
    }

    String issue(long userId, AuthProvider provider, int version, Instant now) { // now는 시험에서 만료된 토큰을 만들 때만 바꿈
        JwtClaimsSet claims = JwtClaimsSet.builder()
                .issuer(ISSUER)
                .subject(Long.toString(userId))
                .id(UUID.randomUUID().toString())
                .claim(PROVIDER_CLAIM, provider.name())
                .claim(VERSION_CLAIM, version)
                .issuedAt(now)
                .expiresAt(now.plus(properties.sessionTtl()))
                .build();
        JwsHeader header = JwsHeader.with(MacAlgorithm.HS256).build();
        return encoder.encode(JwtEncoderParameters.from(header, claims)).getTokenValue();
    }

    // 쿠키에서 읽은 사용자와 판. 판이 users.token_version과 같은지는 필터가 확인
    public record Session(AuthPrincipal principal, int version, Instant expiresAt) {
    }

    // 서명·만료·발급자가 맞으면 사용자와 판, 아니면 비어 있음 (쿠키가 망가졌거나 만료면 로그인 안 한 것으로 봄)
    // ver가 없는 쿠키(판을 넣기 전에 발급)는 0 = 기존 사용자의 처음 판 → 배포 때 로그아웃되지 않고, 비밀번호를 바꾸면 끝남
    public Optional<Session> parse(String token) {
        try {
            Jwt jwt = decoder.decode(token);
            if (!ISSUER.equals(jwt.getClaimAsString("iss")) || jwt.getExpiresAt() == null) {
                return Optional.empty();
            }
            long userId = Long.parseLong(jwt.getSubject());
            AuthProvider provider = AuthProvider.valueOf(jwt.getClaimAsString(PROVIDER_CLAIM));
            Object version = jwt.getClaims().get(VERSION_CLAIM);
            if (version != null && !(version instanceof Number)) {
                return Optional.empty();
            }
            int ver = version == null ? 0 : Math.toIntExact(((Number) version).longValue());
            return Optional.of(new Session(new AuthPrincipal(userId, provider), ver, jwt.getExpiresAt()));
        } catch (JwtException | IllegalArgumentException | NullPointerException | ArithmeticException e) {
            return Optional.empty();
        }
    }

    public Optional<String> readCookie(HttpServletRequest request) {
        Cookie[] cookies = request.getCookies();
        if (cookies == null) {
            return Optional.empty();
        }
        for (Cookie cookie : cookies) {
            if (properties.cookie().name().equals(cookie.getName()) && !cookie.getValue().isBlank()) {
                return Optional.of(cookie.getValue());
            }
        }
        return Optional.empty();
    }

    // 쿠키에 그 사용자의 지금 판을 넣음 — 로그인·가입·간편 로그인, 비밀번호를 바꾼 기기
    public void writeCookie(HttpServletResponse response, User user, AuthProvider provider) {
        String token = issue(user.getId(), provider, user.getTokenVersion());
        response.addHeader(HttpHeaders.SET_COOKIE, cookie(token, properties.sessionTtl().toSeconds()).toString());
    }

    public void clearCookie(HttpServletResponse response) {
        response.addHeader(HttpHeaders.SET_COOKIE, cookie("", 0).toString());
    }

    private ResponseCookie cookie(String value, long maxAgeSeconds) {
        return ResponseCookie.from(properties.cookie().name(), value)
                .httpOnly(true)
                .secure(properties.cookie().secure())
                .sameSite("Lax")
                .path("/")
                .maxAge(maxAgeSeconds)
                .build();
    }

    // 간편 로그인 중간 쿠키(OAuth2 요청) 서명용. 로그인 쿠키와 같은 키지만 앞에 용도를 붙여 서로 바꿔 쓸 수 없게 함
    public byte[] sign(String purpose, byte[] data) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(key);
            mac.update(purpose.getBytes(StandardCharsets.UTF_8));
            mac.update((byte) 0);
            return mac.doFinal(data);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }
}
