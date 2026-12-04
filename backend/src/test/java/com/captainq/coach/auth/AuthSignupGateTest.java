package com.captainq.coach.auth;

import com.captainq.coach.auth.dto.SignupRequest;
import com.captainq.coach.auth.oauth2.SocialProfile;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.time.Duration;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * 두 스위치 조합별 새 계정 만들기 (#204 리뷰).
 * auth.required(로그인 강제) × auth.signup-enabled(가입) — 둘 다 켜져 있을 때만 이메일 가입·간편 로그인 첫 계정을 만듦
 */
class AuthSignupGateTest {

    private static AuthService service(boolean required, boolean signupEnabled, boolean production) {
        AuthProperties.Client off = new AuthProperties.Client("", "");
        AuthProperties props = new AuthProperties("http://localhost:5173", "", Duration.ofDays(7), required, signupEnabled,
                new AuthProperties.Cookie("captainq_auth", true),
                new AuthProperties.OAuth2("http://localhost:5173", off));
        UserRepository users = mock(UserRepository.class);
        UserSocialAccountRepository socials = mock(UserSocialAccountRepository.class);
        PasswordEncoder encoder = mock(PasswordEncoder.class);
        when(users.findByEmail(anyString())).thenReturn(Optional.empty());
        when(socials.findByProviderAndProviderId(any(), anyString())).thenReturn(Optional.empty());
        when(users.saveAndFlush(any())).thenAnswer(invocation -> invocation.getArgument(0));
        when(users.save(any())).thenAnswer(invocation -> invocation.getArgument(0));
        when(encoder.encode(anyString())).thenReturn("hash");
        return new AuthService(users, socials, encoder, props, new DemoAccountPolicy(production, false));
    }

    @org.junit.jupiter.api.Test
    void productionSignupRequiresVerifiedGoogleIdentity() {
        AuthService service = service(true, true, true);
        assertThatThrownBy(() -> service.signup(new SignupRequest("이름", "new@example.com", "abcd1234", true)))
                .isInstanceOf(BusinessException.class).extracting("errorCode").isEqualTo(ErrorCode.SIGNUP_DISABLED);
        assertThatThrownBy(() -> service.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g1", "new@example.com", false, "이름")))
                .isInstanceOf(AuthService.SocialLoginException.class);
        assertThat(service.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g1", "new@example.com", true, "이름")).getEmail())
                .isEqualTo("new@example.com");
    }

    @ParameterizedTest(name = "required={0}, signupEnabled={1} → 열림 {2}")
    @CsvSource({
            "true,  true,  true",
            "true,  false, false",
            "false, true,  false", // 로그인 강제 전에는 가입 스위치가 켜져 있어도 닫힘
            "false, false, false",
    })
    void 두_스위치가_다_켜져야_새_계정을_만듦(boolean required, boolean signupEnabled, boolean open) {
        AuthService service = service(required, signupEnabled, false);
        SignupRequest signup = new SignupRequest("이름", "new@example.com", "abcd1234", true);
        SocialProfile social = new SocialProfile(AuthProvider.GOOGLE, "g-1", "new2@example.com", true, "구글");

        if (open) {
            assertThat(service.signup(signup).getEmail()).isEqualTo("new@example.com");
            assertThat(service.loginWithSocial(social).getEmail()).isEqualTo("new2@example.com");
        } else {
            assertThatThrownBy(() -> service.signup(signup))
                    .isInstanceOf(BusinessException.class)
                    .extracting("errorCode").isEqualTo(ErrorCode.SIGNUP_DISABLED);
            assertThatThrownBy(() -> service.loginWithSocial(social))
                    .isInstanceOf(AuthService.SocialLoginException.class);
        }
    }
}
