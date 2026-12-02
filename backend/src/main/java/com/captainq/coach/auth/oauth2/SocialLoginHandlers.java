package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProperties;
import com.captainq.coach.auth.AuthService;
import com.captainq.coach.auth.AuthTokenService;
import com.captainq.coach.auth.User;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.client.authentication.OAuth2AuthenticationToken;
import org.springframework.security.web.authentication.AuthenticationFailureHandler;
import org.springframework.security.web.authentication.AuthenticationSuccessHandler;

import java.io.IOException;

/**
 * 서비스에서 돌아온 뒤: 성공이면 우리 계정을 찾거나 만들고 로그인 쿠키를 심어 {FRONT_URL}/auth/callback으로,
 * 실패면 {FRONT_URL}/login?error=oauth로 보냄. 서비스의 토큰은 저장하지 않음 (로그인에만 씀)
 */
@Slf4j
@RequiredArgsConstructor
public class SocialLoginHandlers {

    private final AuthService authService;
    private final AuthTokenService tokenService;
    private final AuthProperties properties;

    public AuthenticationSuccessHandler success() {
        return (request, response, authentication) -> {
            SecurityContextHolder.clearContext(); // 이번 요청의 서비스 로그인 정보는 버리고 우리 쿠키로만 로그인
            if (!(authentication instanceof OAuth2AuthenticationToken token)) {
                redirectFailure(response);
                return;
            }
            try {
                SocialProfile profile = SocialProfiles.from(token.getAuthorizedClientRegistrationId(),
                        token.getPrincipal().getAttributes());
                User user = authService.loginWithSocial(profile);
                tokenService.writeCookie(response, user.getId(), profile.provider());
                response.sendRedirect(properties.frontUrl() + "/auth/callback");
            } catch (RuntimeException e) {
                log.warn("간편 로그인 실패 ({}): {}", token.getAuthorizedClientRegistrationId(), e.getMessage());
                redirectFailure(response);
            }
        };
    }

    public AuthenticationFailureHandler failure() {
        return (request, response, exception) -> {
            log.warn("간편 로그인 실패: {}", exception.getMessage());
            redirectFailure(response);
        };
    }

    private void redirectFailure(HttpServletResponse response) throws IOException {
        response.sendRedirect(properties.frontUrl() + "/login?error=oauth");
    }
}
