package com.captainq.coach.auth;

import org.junit.jupiter.api.Test;

import java.time.Duration;
import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class AuthTokenServiceTest {

    static AuthProperties props(String secret, Duration ttl) {
        AuthProperties.Client off = new AuthProperties.Client("", "");
        return new AuthProperties("http://localhost:5173", secret, ttl, true, true, "",
                new AuthProperties.Cookie("captainq_auth", true),
                new AuthProperties.OAuth2("http://localhost:5173", off, off, off));
    }

    private static final String SECRET = "test-secret-test-secret-test-secret-123456";

    @Test
    void 발급한_토큰을_다시_읽음() {
        AuthTokenService service = new AuthTokenService(props(SECRET, Duration.ofDays(7)), false);
        String token = service.issue(42, AuthProvider.KAKAO);
        assertThat(service.parse(token)).contains(new AuthPrincipal(42, AuthProvider.KAKAO));
    }

    @Test
    void 다른_비밀값이나_고친_토큰은_무시() {
        AuthTokenService service = new AuthTokenService(props(SECRET, Duration.ofDays(7)), false);
        AuthTokenService other = new AuthTokenService(props(SECRET + "x", Duration.ofDays(7)), false);
        String token = service.issue(1, AuthProvider.EMAIL);
        assertThat(other.parse(token)).isEmpty();
        assertThat(service.parse(token.substring(0, token.length() - 2) + "aa")).isEmpty();
        assertThat(service.parse("not-a-jwt")).isEmpty();
    }

    @Test
    void 만료된_토큰은_무시() {
        AuthTokenService service = new AuthTokenService(props(SECRET, Duration.ofDays(7)), false);
        String expired = service.issue(1, AuthProvider.EMAIL, Instant.now().minus(Duration.ofDays(8)));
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
        assertThat(service.parse(service.issue(7, AuthProvider.NAVER))).isPresent();
    }
}
