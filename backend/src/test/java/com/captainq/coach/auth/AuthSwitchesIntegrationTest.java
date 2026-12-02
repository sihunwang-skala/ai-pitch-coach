package com.captainq.coach.auth;

import com.captainq.coach.auth.oauth2.SocialProfile;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 스위치를 끈 모습(auth.required=false 기본, auth.signup-enabled=false) — 프론트가 서버 로그인으로 바뀌기 전 단계적 전환과
 * 가입을 막아야 할 때. 기존 API는 열려 있고, 새 계정은 안 만들어짐 (#204 리뷰). Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
@SpringBootTest(properties = {
        "spring.jpa.show-sql=false",
        "analysis.poll-interval-ms=3600000",
        "auth.jwt-secret=integration-test-secret-integration-test-secret",
        "auth.signup-enabled=false",
})
@AutoConfigureMockMvc
class AuthSwitchesIntegrationTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    @DynamicPropertySource
    static void datasource(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }

    @Autowired
    MockMvc mvc;
    @Autowired
    AuthService authService;

    @Test
    void 강제_전에는_기존_API가_열려_있고_me만_로그인_필요() throws Exception {
        mvc.perform(get("/api/proposals")).andExpect(status().isOk());
        mvc.perform(get("/api/auth/me"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
    }

    @Test
    void 가입이_꺼져_있으면_이메일_가입은_403() throws Exception {
        mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"이름\",\"email\":\"new@example.com\",\"password\":\"abcd1234\",\"agreedToTerms\":true}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("SIGNUP_DISABLED"))
                .andExpect(jsonPath("$.message").value("지금은 새로 가입할 수 없어요"));
    }

    @Test
    void 가입이_꺼져_있으면_간편_로그인_첫_계정도_안_만듦() {
        assertThatThrownBy(() -> authService.loginWithSocial(
                new SocialProfile(AuthProvider.GOOGLE, "g-new", "brand-new@example.com", true, "구글")))
                .isInstanceOf(AuthService.SocialLoginException.class);
    }

    @Test
    void 계정_5개는_로컬에서_개발용_비밀번호로_로그인() throws Exception {
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"user5@captainq.dev\",\"password\":\"captainq5!\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.name").value("사용자5"));
    }
}
