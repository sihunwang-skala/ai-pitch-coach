package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProperties;
import org.springframework.security.config.oauth2.client.CommonOAuth2Provider;
import org.springframework.security.oauth2.client.registration.ClientRegistration;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 구글 간편 로그인 설정. 클라이언트 ID가 있을 때만 켬
 * (Spring Boot 기본 설정은 ID가 비면 서버가 안 켜져서, 값 없이도 켜지게 직접 만듦)
 * 카카오·네이버는 12/2에 뺌 — 그 주소로 오면 모르는 서비스로 보고 /login?error=oauth
 */
public class SocialClientRegistrations implements ClientRegistrationRepository {

    public static final String CALLBACK_PATH = "/api/auth/oauth2/callback/";

    private final Map<String, ClientRegistration> registrations = new LinkedHashMap<>();

    public SocialClientRegistrations(AuthProperties properties) {
        AuthProperties.OAuth2 oauth2 = properties.oauth2();
        String redirectUri = oauth2.redirectBase() + CALLBACK_PATH + "{registrationId}";
        if (oauth2.google().enabled()) {
            add(CommonOAuth2Provider.GOOGLE.getBuilder("google")
                    .clientId(oauth2.google().clientId())
                    .clientSecret(oauth2.google().clientSecret())
                    .redirectUri(redirectUri)
                    .build());
        }
    }

    private void add(ClientRegistration registration) {
        registrations.put(registration.getRegistrationId(), registration);
    }

    @Override
    public ClientRegistration findByRegistrationId(String registrationId) {
        return registrations.get(registrationId);
    }
}
