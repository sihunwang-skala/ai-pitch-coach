package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthTokenService;
import com.captainq.coach.auth.AuthProperties;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.core.endpoint.OAuth2AuthorizationRequest;

import java.time.Duration;
import java.util.Map;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;

class CookieAuthorizationRequestRepositoryTest {

    private static AuthProperties props(String secret) {
        AuthProperties.Client off = new AuthProperties.Client("", "");
        return new AuthProperties("http://localhost:5173", secret, Duration.ofDays(7), true, true, "",
                new AuthProperties.Cookie("captainq_auth", true),
                new AuthProperties.OAuth2("http://localhost:5173", off, off, off));
    }

    private static final AuthProperties PROPS = props("test-secret-test-secret-test-secret-123456");
    private final CookieAuthorizationRequestRepository repository =
            new CookieAuthorizationRequestRepository(new AuthTokenService(PROPS, false), PROPS);

    private static OAuth2AuthorizationRequest request() {
        return OAuth2AuthorizationRequest.authorizationCode()
                .authorizationUri("https://accounts.google.com/o/oauth2/v2/auth")
                .clientId("client")
                .redirectUri("http://localhost:5173/api/auth/oauth2/callback/google")
                .scopes(Set.of("openid", "email"))
                .state("state-123")
                .attributes(Map.of("registration_id", "google"))
                .build();
    }

    @Test
    void 서명한_쿠키를_다시_풂() {
        OAuth2AuthorizationRequest decoded = repository.decode(repository.encode(request()));
        assertThat(decoded).isNotNull();
        assertThat(decoded.getState()).isEqualTo("state-123");
        assertThat(decoded.getClientId()).isEqualTo("client");
        assertThat((String) decoded.getAttribute("registration_id")).isEqualTo("google");
    }

    @Test
    void 고친_쿠키나_다른_키로_서명한_쿠키는_버림() {
        String value = repository.encode(request());
        String tampered = "A" + value.substring(1);
        assertThat(repository.decode(tampered)).isNull();
        assertThat(repository.decode("garbage")).isNull();
        AuthProperties other = props("other-secret-other-secret-other-secret-1234");
        String foreign = new CookieAuthorizationRequestRepository(new AuthTokenService(other, false), other).encode(request());
        assertThat(repository.decode(foreign)).isNull();
    }
}
