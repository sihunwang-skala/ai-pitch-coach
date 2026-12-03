package com.captainq.coach.auth;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.AuthorityUtils;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;

/**
 * 요청마다 로그인 쿠키를 읽어 로그인한 사용자로 표시. 쿠키가 없거나 망가졌으면 그냥 넘김 (막는 건 SecurityConfig의 규칙)
 * 망가진 쿠키 때문에 로그인·가입 요청까지 막히지 않게 여기서는 오류를 내지 않음
 */
@RequiredArgsConstructor
public class JwtCookieAuthenticationFilter extends OncePerRequestFilter {

    private final AuthTokenService tokenService;
    private final AuthService authService;

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        tokenService.readCookie(request)
                .flatMap(tokenService::parse)
                .filter(principal -> authService.canUseSession(principal.userId()))
                .ifPresent(principal -> {
                    var authentication = UsernamePasswordAuthenticationToken.authenticated(
                            principal, null, AuthorityUtils.createAuthorityList("ROLE_USER"));
                    SecurityContext context = SecurityContextHolder.createEmptyContext();
                    context.setAuthentication(authentication);
                    SecurityContextHolder.setContext(context);
                });
        chain.doFilter(request, response);
    }
}
