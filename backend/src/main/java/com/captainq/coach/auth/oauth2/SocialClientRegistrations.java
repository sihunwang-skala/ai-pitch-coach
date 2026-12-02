package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProperties;
import org.springframework.security.config.oauth2.client.CommonOAuth2Provider;
import org.springframework.security.oauth2.client.registration.ClientRegistration;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;
import org.springframework.security.oauth2.core.AuthorizationGrantType;
import org.springframework.security.oauth2.core.ClientAuthenticationMethod;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 구글·카카오·네이버 간편 로그인 설정. 클라이언트 ID가 있는 서비스만 켬
 * (Spring Boot 기본 설정은 ID가 비면 서버가 안 켜져서, 값 없이도 켜지게 직접 만듦)
 * 카카오·네이버는 Spring에 기본 주소가 없어서 각 개발자 문서의 주소를 적음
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
        if (oauth2.kakao().enabled()) {
            add(ClientRegistration.withRegistrationId("kakao")
                    .clientId(oauth2.kakao().clientId())
                    .clientSecret(oauth2.kakao().clientSecret())
                    .clientAuthenticationMethod(ClientAuthenticationMethod.CLIENT_SECRET_POST)
                    .authorizationGrantType(AuthorizationGrantType.AUTHORIZATION_CODE)
                    .redirectUri(redirectUri)
                    .scope("profile_nickname", "account_email") // 카카오 콘솔 동의 항목에서 닉네임·카카오계정(이메일)을 켜야 함
                    .authorizationUri("https://kauth.kakao.com/oauth/authorize")
                    .tokenUri("https://kauth.kakao.com/oauth/token")
                    .userInfoUri("https://kapi.kakao.com/v2/user/me")
                    .userNameAttributeName("id")
                    .clientName("Kakao")
                    .build());
        }
        if (oauth2.naver().enabled()) {
            add(ClientRegistration.withRegistrationId("naver")
                    .clientId(oauth2.naver().clientId())
                    .clientSecret(oauth2.naver().clientSecret())
                    .clientAuthenticationMethod(ClientAuthenticationMethod.CLIENT_SECRET_POST)
                    .authorizationGrantType(AuthorizationGrantType.AUTHORIZATION_CODE)
                    .redirectUri(redirectUri)
                    // scope 없음: 네이버는 콘솔의 제공 정보 선택(이름·이메일)을 따름
                    .authorizationUri("https://nid.naver.com/oauth2.0/authorize")
                    .tokenUri("https://nid.naver.com/oauth2.0/token")
                    .userInfoUri("https://openapi.naver.com/v1/nid/me")
                    .userNameAttributeName("response")
                    .clientName("Naver")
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
