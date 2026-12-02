package com.captainq.coach.auth;

import com.captainq.coach.global.exception.ErrorCode;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.Collection;
import java.util.Locale;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * CSRF 막기 — /api/**의 상태를 바꾸는 요청(POST·PUT·PATCH·DELETE)은 우리 화면에서 온 것만 받음 (#204 리뷰).
 * 운영 주소 g3-1.skala-gj.com은 다른 팀 주소와 상위 도메인이 같아 브라우저가 "같은 사이트"로 봐서, SameSite=Lax 쿠키만으로는
 * 다른 팀 주소에서 보낸 POST에도 로그인 쿠키가 실림. 그래서 Origin을 정확히 비교함
 *
 * 규칙
 * - Origin이 있으면: 허용 목록(FRONT_URL + AUTH_ALLOWED_ORIGINS) 또는 요청을 받은 주소와 같은 host:port여야 함. "null"은 거부
 * - Origin이 없고 Referer가 있으면: Referer의 출처로 같은 비교
 * - 둘 다 없으면 통과: 브라우저는 다른 출처로 POST할 때 늘 Origin을 붙이므로, 없는 건 curl·서버 같은 브라우저 밖 요청.
 *   이런 요청은 남의 브라우저 쿠키를 실어 보낼 수 없어서 CSRF가 아님
 * - GET·HEAD·OPTIONS는 상태를 안 바꿔서 검사 안 함. 간편 로그인 콜백(GET)은 state 검사, /internal/**(엔진)은 자체 토큰으로 막음
 */
public class OriginCheckFilter extends OncePerRequestFilter {

    private static final Set<String> SAFE_METHODS = Set.of("GET", "HEAD", "OPTIONS", "TRACE");

    private final Set<String> allowedOrigins;

    public OriginCheckFilter(Collection<String> allowedOrigins) {
        this.allowedOrigins = allowedOrigins.stream()
                .map(OriginCheckFilter::normalize)
                .filter(origin -> origin != null)
                .collect(Collectors.toUnmodifiableSet());
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return SAFE_METHODS.contains(request.getMethod()) || !request.getRequestURI().startsWith("/api/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String origin = request.getHeader(HttpHeaders.ORIGIN);
        if (origin == null) {
            String referer = request.getHeader(HttpHeaders.REFERER);
            origin = referer == null ? null : normalize(referer);
            if (referer != null && origin == null) { // 읽을 수 없는 Referer
                reject(response);
                return;
            }
        }
        if (origin != null && !isAllowed(normalize(origin), request)) {
            reject(response);
            return;
        }
        chain.doFilter(request, response);
    }

    private boolean isAllowed(String origin, HttpServletRequest request) {
        if (origin == null) { // "null"이나 망가진 값
            return false;
        }
        if (allowedOrigins.contains(origin)) {
            return true;
        }
        // 같은 주소에서 온 요청 (Swagger 화면, Vite 프록시로 다른 포트에 띄운 화면). 배포는 앞단에서 https를 풀어서 scheme은 안 봄
        String host = request.getHeader(HttpHeaders.HOST);
        return host != null && origin.substring(origin.indexOf("://") + 3).equals(host.toLowerCase(Locale.ROOT));
    }

    // "https://Example.com:443/path" → "https://example.com" (scheme://host[:port], 기본 포트는 뺌). 읽을 수 없으면 null
    static String normalize(String value) {
        if (value == null || value.isBlank() || "null".equals(value.trim())) {
            return null;
        }
        try {
            URI uri = URI.create(value.trim());
            String scheme = uri.getScheme();
            String host = uri.getHost();
            if (scheme == null || host == null) {
                return null;
            }
            scheme = scheme.toLowerCase(Locale.ROOT);
            int port = uri.getPort();
            boolean defaultPort = port == -1 || (scheme.equals("https") && port == 443) || (scheme.equals("http") && port == 80);
            return scheme + "://" + host.toLowerCase(Locale.ROOT) + (defaultPort ? "" : ":" + port);
        } catch (IllegalArgumentException e) {
            return null;
        }
    }

    private static void reject(HttpServletResponse response) throws IOException {
        ErrorCode code = ErrorCode.FORBIDDEN_ORIGIN;
        response.setStatus(code.getStatus().value());
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write("{\"code\":\"" + code.name() + "\",\"message\":\"" + code.getMessage() + "\"}");
    }
}
