package com.captainq.coach.auth;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;

import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class AuthTokenServiceTest {

    static AuthProperties props(String secret, Duration ttl) {
        AuthProperties.Client off = new AuthProperties.Client("", "");
        return new AuthProperties("http://localhost:5173", secret, ttl, true, true,
                new AuthProperties.Cookie("captainq_auth", true),
                new AuthProperties.OAuth2("http://localhost:5173", off));
    }

    private static final String SECRET = "test-secret-test-secret-test-secret-123456";

    @Test
    void 발급한_토큰을_다시_읽음() {
        AuthTokenService service = new AuthTokenService(props(SECRET, Duration.ofDays(7)), false);
        String token = service.issue(42, AuthProvider.GOOGLE, 3);
        assertThat(service.parse(token)).hasValueSatisfying(session -> {
            assertThat(session.principal()).isEqualTo(new AuthPrincipal(42, AuthProvider.GOOGLE));
            assertThat(session.version()).isEqualTo(3);
        });
    }

    // 판(ver)을 넣기 전에 발급한 쿠키 = 판 0 (배포 때 로그인이 끊기지 않게)
    @Test
    void ver가_없는_옛_토큰은_판_0() {
        AuthTokenService service = new AuthTokenService(props(SECRET, Duration.ofDays(7)), false);
        assertThat(service.parse(legacyToken(SECRET, 42)))
                .hasValueSatisfying(session -> {
                    assertThat(session.principal()).isEqualTo(new AuthPrincipal(42, AuthProvider.EMAIL));
                    assertThat(session.version()).isZero();
                });
    }

    // 이 PR 전의 AuthTokenService.issue와 같은 모양 (ver 없음)
    static String legacyToken(String secret, long userId) {
        var key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        Instant now = Instant.now();
        JwtClaimsSet claims = JwtClaimsSet.builder()
                .issuer("captainq")
                .subject(Long.toString(userId))
                .claim("provider", AuthProvider.EMAIL.name())
                .issuedAt(now)
                .expiresAt(now.plus(Duration.ofDays(7)))
                .build();
        return NimbusJwtEncoder.withSecretKey(key).build()
                .encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(), claims))
                .getTokenValue();
    }

    @Test
    void 다른_비밀값이나_고친_토큰은_무시() {
        AuthTokenService service = new AuthTokenService(props(SECRET, Duration.ofDays(7)), false);
        AuthTokenService other = new AuthTokenService(props(SECRET + "x", Duration.ofDays(7)), false);
        String token = service.issue(1, AuthProvider.EMAIL, 0);
        assertThat(other.parse(token)).isEmpty();
        assertThat(service.parse(token.substring(0, token.length() - 2) + "aa")).isEmpty();
        assertThat(service.parse("not-a-jwt")).isEmpty();
    }

    @Test
    void 만료된_토큰은_무시() {
        AuthTokenService service = new AuthTokenService(props(SECRET, Duration.ofDays(7)), false);
        String expired = service.issue(1, AuthProvider.EMAIL, 0, Instant.now().minus(Duration.ofDays(8)));
        assertThat(service.parse(expired)).isEmpty();
    }

    @Test
    void 짧은_비밀값은_켜지지_않음() {
        assertThatThrownBy(() -> new AuthTokenService(props("short", Duration.ofDays(7)), false))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test
    void 배포에서는_비밀값이_없으면_켜지지_않음() {
        assertThatThrownBy(() -> new AuthTokenService(props("", Duration.ofDays(7)), true))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test
    void 비밀값이_없으면_임시_키() {
        AuthTokenService service = new AuthTokenService(props("", Duration.ofDays(7)), false);
        assertThat(service.parse(service.issue(7, AuthProvider.GOOGLE, 0))).isPresent();
    }
}
