package com.captainq.coach.auth;

import com.captainq.coach.auth.oauth2.SocialProfile;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 로그인 전체 흐름을 임시 PostgreSQL에서 확인 (V4 users 표, 개발용 계정 5개, 쿠키, /api/** 막기, 간편 로그인 연결).
 * 운영의 최종 모습(auth.required=true, 가입 켬)으로 켬. 스위치를 끈 모습은 AuthSwitchesIntegrationTest
 * 구글만 가짜 클라이언트 ID로 켬 (카카오·네이버는 12/2에 뺌). Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
@SpringBootTest(properties = {
        "spring.jpa.show-sql=false",
        "analysis.poll-interval-ms=3600000", // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
        "auth.jwt-secret=integration-test-secret-integration-test-secret",
        "auth.required=true",
        "auth.signup-enabled=true",
        "auth.front-url=http://front.test",
        "auth.oauth2.redirect-base=http://front.test",
        "auth.oauth2.google.client-id=google-test-client",
        "auth.oauth2.google.client-secret=google-test-secret",
})
@AutoConfigureMockMvc
class AuthIntegrationTest {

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
    @Autowired
    UserRepository userRepository;

    private static String uniqueEmail() {
        return "u" + UUID.randomUUID().toString().substring(0, 8) + "@example.com";
    }

    private static Cookie authCookie(MvcResult result) {
        Cookie cookie = result.getResponse().getCookie("captainq_auth");
        assertThat(cookie).isNotNull();
        assertThat(cookie.isHttpOnly()).isTrue();
        assertThat(cookie.getSecure()).isTrue();
        assertThat(result.getResponse().getHeader(HttpHeaders.SET_COOKIE)).contains("SameSite=Lax");
        return cookie;
    }

    private String signupBody(String name, String email, String password) {
        return """
                {"name":"%s","email":"%s","password":"%s","agreedToTerms":true}""".formatted(name, email, password);
    }

    @Test
    void 미리_넣은_계정으로_로그인하고_me() throws Exception {
        MvcResult login = mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"user1@captainq.dev\",\"password\":\"captainq1!\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.name").value("사용자1"))
                .andExpect(jsonPath("$.provider").value("EMAIL"))
                .andReturn();
        mvc.perform(get("/api/auth/me").cookie(authCookie(login)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.email").value("user1@captainq.dev"))
                .andExpect(jsonPath("$.userId").isNumber());
    }

    @Test
    void 가입하면_바로_로그인되고_같은_이메일은_409() throws Exception {
        String email = uniqueEmail();
        MvcResult signup = mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                        .content(signupBody("새 사람", email, "abcd1234")))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.name").value("새 사람"))
                .andExpect(jsonPath("$.email").value(email))
                .andExpect(jsonPath("$.provider").value("EMAIL"))
                .andReturn();
        mvc.perform(get("/api/auth/me").cookie(authCookie(signup))).andExpect(status().isOk());

        mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                        .content(signupBody("또", email.toUpperCase(), "abcd1234")))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("EMAIL_ALREADY_EXISTS"))
                .andExpect(jsonPath("$.message").value("이미 가입한 이메일이에요"));

        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + email.toUpperCase() + "\",\"password\":\"abcd1234\"}"))
                .andExpect(status().isOk());
    }

    @Test
    void 가입_입력_검사() throws Exception {
        mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                        .content(signupBody("이름", uniqueEmail(), "abcdefgh")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_INPUT"));
        mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"이름\",\"email\":\"" + uniqueEmail() + "\",\"password\":\"abcd1234\",\"agreedToTerms\":false}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("약관에 동의해 주세요"));
    }

    @Test
    void 틀린_비밀번호와_없는_이메일은_같은_401() throws Exception {
        for (String body : List.of(
                "{\"email\":\"user2@captainq.dev\",\"password\":\"wrong1234\"}",
                "{\"email\":\"nobody@example.com\",\"password\":\"wrong1234\"}")) {
            mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON).content(body))
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.code").value("INVALID_CREDENTIALS"))
                    .andExpect(jsonPath("$.message").value("이메일 또는 비밀번호가 맞지 않아요"));
        }
    }

    @Test
    void 기존_API는_로그인해야_열림() throws Exception {
        mvc.perform(get("/api/proposals"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"))
                .andExpect(jsonPath("$.message").value("로그인이 필요해요"));
        mvc.perform(get("/api/auth/me")).andExpect(status().isUnauthorized());
        mvc.perform(get("/api/proposals").cookie(new Cookie("captainq_auth", "broken")))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/health")).andExpect(status().isOk());

        MvcResult login = mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"user3@captainq.dev\",\"password\":\"captainq3!\"}"))
                .andReturn();
        mvc.perform(get("/api/proposals").cookie(authCookie(login))).andExpect(status().isOk());
    }

    @Test
    void 망가진_쿠키가_있어도_로그인은_됨() throws Exception {
        mvc.perform(post("/api/auth/login").cookie(new Cookie("captainq_auth", "expired-or-broken"))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"user4@captainq.dev\",\"password\":\"captainq4!\"}"))
                .andExpect(status().isOk());
    }

    @Test
    void 로그아웃은_쿠키를_지움() throws Exception {
        MvcResult logout = mvc.perform(post("/api/auth/logout")).andExpect(status().isNoContent()).andReturn();
        Cookie cleared = logout.getResponse().getCookie("captainq_auth");
        assertThat(cleared).isNotNull();
        assertThat(cleared.getMaxAge()).isZero();
    }

    @Test
    void repeatedPasswordFailuresAreLimitedPerNormalizedAccount() throws Exception {
        String email = uniqueEmail();
        for (int i = 0; i < 8; i++) {
            mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                            .content(loginBody(i % 2 == 0 ? email : email.toUpperCase(java.util.Locale.ROOT), "bad12345")))
                    .andExpect(status().isUnauthorized());
        }
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content(loginBody(email, "bad12345")))
                .andExpect(status().isTooManyRequests()).andExpect(jsonPath("$.code").value("LOGIN_ATTEMPTS_LIMIT"));
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content(loginBody("user1@captainq.dev", "captainq1!")))
                .andExpect(status().isOk());
    }

    @Test
    void logoutRevokesOnlyPresentedCookie() throws Exception {
        String login = loginBody("user1@captainq.dev", "captainq1!");
        Cookie first = authCookie(mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON).content(login))
                .andExpect(status().isOk()).andReturn());
        Cookie second = authCookie(mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON).content(login))
                .andExpect(status().isOk()).andReturn());
        assertThat(first.getValue()).isNotEqualTo(second.getValue());

        mvc.perform(post("/api/auth/logout").cookie(first)).andExpect(status().isNoContent());
        mvc.perform(get("/api/auth/me").cookie(first)).andExpect(status().isUnauthorized());
        mvc.perform(get("/api/auth/me").cookie(second)).andExpect(status().isOk());
    }

    private static String loginBody(String email, String password) {
        return """
                {"email":"%s","password":"%s"}
                """.formatted(email, password);
    }

    @Test
    void 구글_로그인_시작은_구글로_보내고_중간_쿠키를_심음() throws Exception {
        MvcResult result = mvc.perform(get("/api/auth/oauth2/authorization/google"))
                .andExpect(status().isFound())
                .andReturn();
        String location = result.getResponse().getHeader(HttpHeaders.LOCATION);
        assertThat(location).startsWith("https://accounts.google.com/");
        assertThat(location).contains("client_id=google-test-client");
        assertThat(location).contains("redirect_uri=http://front.test/api/auth/oauth2/callback/google");
        Cookie pending = result.getResponse().getCookie("captainq_oauth2");
        assertThat(pending).isNotNull();
        assertThat(pending.getPath()).isEqualTo("/api/auth/oauth2");
        assertThat(result.getRequest().getSession(false)).isNull(); // 세션을 만들지 않음
    }

    @Test
    void 꺼진_서비스나_모르는_서비스는_로그인_화면으로() throws Exception {
        for (String provider : List.of("kakao", "naver", "nope")) {
            mvc.perform(get("/api/auth/oauth2/authorization/" + provider))
                    .andExpect(status().isFound())
                    .andExpect(header().string(HttpHeaders.LOCATION, "http://front.test/login?error=oauth"));
        }
    }

    @Test
    void 중간_쿠키_없이_콜백이_오면_실패로_보냄() throws Exception {
        mvc.perform(get("/api/auth/oauth2/callback/google").param("code", "abc").param("state", "xyz"))
                .andExpect(status().isFound())
                .andExpect(header().string(HttpHeaders.LOCATION, "http://front.test/login?error=oauth"));
        mvc.perform(get("/api/auth/oauth2/callback/google").param("error", "access_denied").param("state", "xyz"))
                .andExpect(status().isFound())
                .andExpect(header().string(HttpHeaders.LOCATION, "http://front.test/login?error=oauth"));
    }

    @Test
    void 간편_로그인_처음이면_계정을_만들고_다시_오면_같은_계정() {
        String email = uniqueEmail();
        User first = authService.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g-" + email, email, false, "구글"));
        User again = authService.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g-" + email, email, false, "구글"));
        assertThat(again.getId()).isEqualTo(first.getId());
        assertThat(first.getName()).isEqualTo("구글");
        assertThat(first.getPasswordHash()).isNull();
    }

    @Test
    void 이메일로_가입한_계정에는_간편_로그인을_연결하지_않음() throws Exception {
        // 이메일 가입은 주소 확인이 없어서, 남이 먼저 가입해 둔 계정일 수 있음 (#204 리뷰)
        String email = uniqueEmail();
        mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                .content(signupBody("이메일 가입", email, "abcd1234"))).andExpect(status().isCreated());

        assertThatThrownBy(() -> authService.loginWithSocial(
                new SocialProfile(AuthProvider.GOOGLE, "g-" + email, email.toUpperCase(), true, "구글")))
                .isInstanceOf(AuthService.SocialLoginException.class);
        assertThatThrownBy(() -> authService.loginWithSocial(
                new SocialProfile(AuthProvider.GOOGLE, "g2-" + email, null, false, "구글")))
                .isInstanceOf(AuthService.SocialLoginException.class);

        // 이메일 로그인은 그대로 됨
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + email + "\",\"password\":\"abcd1234\"}"))
                .andExpect(status().isOk());
    }

    @Test
    void 양쪽_다_확인된_간편_로그인끼리만_같은_계정으로_연결() {
        String email = uniqueEmail();
        User google = authService.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g-" + email, email, true, "구글"));
        assertThat(google.isEmailVerified()).isTrue();

        // 같은 이메일의 다른 구글 회원 번호 (확인된 이메일) → 같은 계정
        User other = authService.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g2-" + email, email, true, "다른 이름"));
        assertThat(other.getId()).isEqualTo(google.getId());
        assertThat(other.getName()).isEqualTo("구글"); // 이름은 처음 가입한 그대로

        // 확인 안 된 이메일이면 연결하지 않음
        assertThatThrownBy(() -> authService.loginWithSocial(
                new SocialProfile(AuthProvider.GOOGLE, "g3-" + email, email, false, "확인 안 됨")))
                .isInstanceOf(AuthService.SocialLoginException.class);
    }

    @Test
    void 확인_안_된_간편_계정에는_확인된_간편_로그인도_연결하지_않음() {
        String email = uniqueEmail();
        authService.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g-" + email, email, false, "확인 안 됨"));
        assertThatThrownBy(() -> authService.loginWithSocial(
                new SocialProfile(AuthProvider.GOOGLE, "g2-" + email, email, true, "구글")))
                .isInstanceOf(AuthService.SocialLoginException.class);
    }

    @Test
    void 간편_로그인으로만_가입한_계정은_비밀번호_로그인_안_됨() throws Exception {
        String email = uniqueEmail();
        authService.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g-" + email, email, true, "구글"));
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + email + "\",\"password\":\"abcd1234\"}"))
                .andExpect(status().isUnauthorized());
        mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                        .content(signupBody("가입", email, "abcd1234")))
                .andExpect(status().isConflict());
    }

    @Test
    void 다른_곳에서_온_상태_바꾸는_요청은_403() throws Exception {
        MvcResult login = mvc.perform(post("/api/auth/login").header("Origin", "http://front.test")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"user1@captainq.dev\",\"password\":\"captainq1!\"}"))
                .andExpect(status().isOk())
                .andReturn();
        Cookie cookie = authCookie(login);

        mvc.perform(post("/api/auth/logout").cookie(cookie).header("Origin", "https://g2-1.skala-gj.com"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN_ORIGIN"));
        mvc.perform(post("/api/auth/logout").cookie(cookie).header("Origin", "https://front.test")) // 허용한 건 http — scheme이 다름
                .andExpect(status().isForbidden());
        mvc.perform(post("/api/proposals").cookie(cookie).header("Origin", "https://evil.example")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"title\":\"x\"}"))
                .andExpect(status().isForbidden());
        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                        .multipart("/api/proposals/1/attempts/1/analyze").cookie(cookie).header("Origin", "https://evil.example"))
                .andExpect(status().isForbidden());

        mvc.perform(post("/api/proposals").cookie(cookie).header("Origin", "http://front.test")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"title\":\"x\"}"))
                .andExpect(status().isCreated());
        mvc.perform(post("/api/auth/logout").cookie(cookie).header("Origin", "http://front.test"))
                .andExpect(status().isNoContent());
    }
}
