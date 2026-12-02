package com.captainq.coach.auth;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockFilterChain;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

// CSRF 막기 규칙 (OriginCheckFilter): 허용한 화면 주소와 scheme·host·포트까지 같아야 함, Origin·Referer가 둘 다 없으면 브라우저 밖 요청이라 통과
class OriginCheckFilterTest {

    private final OriginCheckFilter filter =
            new OriginCheckFilter(List.of("https://g3-1.skala-gj.com", "http://localhost:5173"));

    private int status(String method, String path, String origin, String referer) throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest(method, path);
        request.addHeader("Host", "backend.internal:8080");
        if (origin != null) request.addHeader("Origin", origin);
        if (referer != null) request.addHeader("Referer", referer);
        MockHttpServletResponse response = new MockHttpServletResponse();
        MockFilterChain chain = new MockFilterChain();
        filter.doFilter(request, response, chain);
        return chain.getRequest() == null ? response.getStatus() : 200;
    }

    @Test
    void 우리_화면에서_온_요청은_통과() throws Exception {
        assertThat(status("POST", "/api/proposals", "https://g3-1.skala-gj.com", null)).isEqualTo(200);
        assertThat(status("POST", "/api/proposals", "HTTPS://G3-1.skala-gj.com:443", null)).isEqualTo(200);
        assertThat(status("DELETE", "/api/proposals/1", "http://localhost:5173", null)).isEqualTo(200);
        assertThat(status("POST", "/api/auth/logout", null, "https://g3-1.skala-gj.com/proposals/3")).isEqualTo(200);
    }

    @Test
    void 같은_상위_도메인의_다른_팀_주소나_모르는_곳은_403() throws Exception {
        assertThat(status("POST", "/api/auth/logout", "https://g2-1.skala-gj.com", null)).isEqualTo(403);
        assertThat(status("PATCH", "/api/proposals/1", "https://evil.example", null)).isEqualTo(403);
        assertThat(status("POST", "/api/proposals/1/attempts/1/analyze", "http://localhost:5173.evil.example", null)).isEqualTo(403);
        assertThat(status("POST", "/api/proposals", null, "https://evil.example/page")).isEqualTo(403);
        assertThat(status("PUT", "/api/proposals/1/script/slides/1", "null", null)).isEqualTo(403);
        assertThat(status("POST", "/api/proposals", null, "not a url")).isEqualTo(403);
    }

    @Test
    void 같은_호스트라도_scheme이나_포트가_다르면_403() throws Exception {
        assertThat(status("POST", "/api/proposals", "https://g3-1.skala-gj.com", null)).isEqualTo(200);
        assertThat(status("POST", "/api/proposals", "http://g3-1.skala-gj.com", null)).isEqualTo(403);
        assertThat(status("POST", "/api/proposals", null, "http://g3-1.skala-gj.com/proposals")).isEqualTo(403);
        assertThat(status("POST", "/api/proposals", "https://g3-1.skala-gj.com:8443", null)).isEqualTo(403);
        assertThat(status("POST", "/api/proposals", "https://g2-1.skala-gj.com", null)).isEqualTo(403);
    }

    @Test
    void 요청을_받은_주소와_같아도_허용_목록에_없으면_403() throws Exception { // Host만 같다고 통과시키지 않음
        assertThat(status("POST", "/api/proposals", "http://backend.internal:8080", null)).isEqualTo(403);
    }

    @Test
    void Origin과_Referer가_없으면_브라우저_밖_요청이라_통과() throws Exception {
        assertThat(status("POST", "/api/auth/login", null, null)).isEqualTo(200);
    }

    @Test
    void 읽기_요청과_api_밖은_검사_안_함() throws Exception {
        assertThat(status("GET", "/api/proposals", "https://evil.example", null)).isEqualTo(200);
        assertThat(status("POST", "/internal/engine-archive/x/y", "https://evil.example", null)).isEqualTo(200);
    }
}
