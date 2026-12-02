package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProperties;
import com.captainq.coach.auth.AuthTokenService;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseCookie;
import org.springframework.security.oauth2.client.web.AuthorizationRequestRepository;
import org.springframework.security.oauth2.core.endpoint.OAuth2AuthorizationRequest;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.ObjectInputFilter;
import java.io.ObjectInputStream;
import java.io.ObjectOutputStream;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.Base64;

/**
 * 간편 로그인 중간 상태(state 등)를 세션 대신 서명한 쿠키에 둠.
 * 서버가 여러 대여도 서비스에서 돌아온 요청이 다른 서버로 가도 됨. 3분만 유효, 콜백 주소에만 실림
 * 쿠키 = base64url(직렬화한 요청) "." base64url(HMAC) — 서명이 맞을 때만 풀고, 풀 때도 Spring Security·java 클래스만 허용
 */
public class CookieAuthorizationRequestRepository implements AuthorizationRequestRepository<OAuth2AuthorizationRequest> {

    static final String COOKIE_NAME = "captainq_oauth2";
    private static final String COOKIE_PATH = "/api/auth/oauth2";
    private static final Duration TTL = Duration.ofMinutes(3);
    private static final String SIGN_PURPOSE = "oauth2-authorization-request";
    private static final ObjectInputFilter ALLOWED_CLASSES =
            ObjectInputFilter.Config.createFilter("java.**;org.springframework.security.**;!*");

    private final AuthTokenService tokenService;
    private final boolean secure;

    public CookieAuthorizationRequestRepository(AuthTokenService tokenService, AuthProperties properties) {
        this.tokenService = tokenService;
        this.secure = properties.cookie().secure();
    }

    @Override
    public OAuth2AuthorizationRequest loadAuthorizationRequest(HttpServletRequest request) {
        Cookie[] cookies = request.getCookies();
        if (cookies == null) {
            return null;
        }
        for (Cookie cookie : cookies) {
            if (COOKIE_NAME.equals(cookie.getName())) {
                return decode(cookie.getValue());
            }
        }
        return null;
    }

    @Override
    public void saveAuthorizationRequest(OAuth2AuthorizationRequest authorizationRequest, HttpServletRequest request,
                                         HttpServletResponse response) {
        if (authorizationRequest == null) {
            clear(response);
            return;
        }
        response.addHeader(HttpHeaders.SET_COOKIE, cookie(encode(authorizationRequest), TTL.toSeconds()).toString());
    }

    @Override
    public OAuth2AuthorizationRequest removeAuthorizationRequest(HttpServletRequest request, HttpServletResponse response) {
        OAuth2AuthorizationRequest loaded = loadAuthorizationRequest(request);
        clear(response);
        return loaded;
    }

    private void clear(HttpServletResponse response) {
        response.addHeader(HttpHeaders.SET_COOKIE, cookie("", 0).toString());
    }

    private ResponseCookie cookie(String value, long maxAgeSeconds) {
        return ResponseCookie.from(COOKIE_NAME, value)
                .httpOnly(true)
                .secure(secure)
                .sameSite("Lax") // 서비스에서 돌아오는 건 최상위 GET 이동이라 Lax여도 실림
                .path(COOKIE_PATH)
                .maxAge(maxAgeSeconds)
                .build();
    }

    String encode(OAuth2AuthorizationRequest authorizationRequest) {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (ObjectOutputStream out = new ObjectOutputStream(bytes)) {
            out.writeObject(authorizationRequest);
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
        byte[] payload = bytes.toByteArray();
        Base64.Encoder b64 = Base64.getUrlEncoder().withoutPadding();
        return b64.encodeToString(payload) + "." + b64.encodeToString(tokenService.sign(SIGN_PURPOSE, payload));
    }

    OAuth2AuthorizationRequest decode(String value) {
        try {
            int dot = value.indexOf('.');
            if (dot < 0) {
                return null;
            }
            Base64.Decoder b64 = Base64.getUrlDecoder();
            byte[] payload = b64.decode(value.substring(0, dot));
            byte[] signature = b64.decode(value.substring(dot + 1));
            if (!MessageDigest.isEqual(signature, tokenService.sign(SIGN_PURPOSE, payload))) {
                return null;
            }
            try (ObjectInputStream in = new ObjectInputStream(new ByteArrayInputStream(payload))) {
                in.setObjectInputFilter(ALLOWED_CLASSES);
                return in.readObject() instanceof OAuth2AuthorizationRequest r ? r : null;
            }
        } catch (IOException | ClassNotFoundException | IllegalArgumentException e) {
            return null;
        }
    }
}
