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
 * 서명이 맞아도 사용자가 없거나(탈퇴) 판이 다르면(비밀번호를 바꿈) 로그인 안 한 것으로 봄 — 다른 기기의 쿠키도 서버에서 끝남 (#371 리뷰).
 * 확인은 기본 키로 users.token_version 한 칸만 읽음. 그런 쿠키로 401이 나면 SecurityConfig가 쿠키도 지움 (/me 규칙과 같음)
 */
@RequiredArgsConstructor
public class JwtCookieAuthenticationFilter extends OncePerRequestFilter {

    // 서명은 맞지만 끝난 쿠키였다는 표시. 401을 쓸 때 쿠키를 지우는 데 씀
    static final String REVOKED_COOKIE = JwtCookieAuthenticationFilter.class.getName() + ".REVOKED";

    private final AuthTokenService tokenService;
    private final UserRepository userRepository;
    private final AuthService authService;

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        tokenService.readCookie(request)
                .flatMap(tokenService::parse)
                .ifPresent(session -> {
                    if (!isCurrent(session)) {
                        request.setAttribute(REVOKED_COOKIE, Boolean.TRUE);
                        return;
                    }
                    // 시연 계정 운영 제한 (develop) — 막힌 계정은 로그인 안 한 것으로만 봄
                    if (!authService.canUseSession(session.principal().userId())) {
                        return;
                    }
                    var authentication = UsernamePasswordAuthenticationToken.authenticated(
                            session.principal(), null, AuthorityUtils.createAuthorityList("ROLE_USER"));
                    SecurityContext context = SecurityContextHolder.createEmptyContext();
                    context.setAuthentication(authentication);
                    SecurityContextHolder.setContext(context);
                });
        chain.doFilter(request, response);
    }

    private boolean isCurrent(AuthTokenService.Session session) {
        return userRepository.findTokenVersionById(session.principal().userId())
                .map(version -> version == session.version())
                .orElse(false);
    }
}
