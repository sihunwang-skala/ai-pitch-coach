package com.captainq.coach.auth;

import com.captainq.coach.auth.oauth2.SocialClientRegistrations;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;

// 웹 서버가 아니어도(시험의 WebApplicationType.NONE) 필요한 로그인 부품. 보안 필터 규칙은 SecurityConfig
@Configuration
@EnableConfigurationProperties(AuthProperties.class)
public class AuthConfig {

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    public ClientRegistrationRepository clientRegistrationRepository(AuthProperties properties) {
        return new SocialClientRegistrations(properties);
    }
}
