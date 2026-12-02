package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProperties;
import org.springframework.security.config.oauth2.client.CommonOAuth2Provider;
import org.springframework.security.oauth2.client.registration.ClientRegistration;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;

/** Google OAuth 클라이언트 ID가 설정된 경우에만 로그인을 활성화한다. */
public class SocialClientRegistrations implements ClientRegistrationRepository {

    public static final String CALLBACK_PATH = "/api/auth/oauth2/callback/";
    private final ClientRegistration google;

    public SocialClientRegistrations(AuthProperties properties) {
        AuthProperties.OAuth2 oauth2 = properties.oauth2();
        if (oauth2.google().enabled()) {
            google = CommonOAuth2Provider.GOOGLE.getBuilder("google")
                    .clientId(oauth2.google().clientId())
                    .clientSecret(oauth2.google().clientSecret())
                    .redirectUri(oauth2.redirectBase() + CALLBACK_PATH + "google")
                    .build();
        } else {
            google = null;
        }
    }

    @Override
    public ClientRegistration findByRegistrationId(String registrationId) {
        return "google".equals(registrationId) ? google : null;
    }
}
