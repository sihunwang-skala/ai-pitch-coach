package com.captainq.coach.auth;

import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.auth.oauth2.SocialProfile;
import com.captainq.coach.proposal.ProposalRepository;
import com.jayway.jsonpath.JsonPath;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 계정 설정 API (QA 피드백 16번): PATCH /api/auth/me · PUT /api/auth/me/password · DELETE /api/auth/me.
 * 운영 최종 모습(auth.required=true, 가입 켬)으로 임시 PostgreSQL에서 확인. Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
@SpringBootTest(properties = {
        "spring.jpa.show-sql=false",
        "analysis.poll-interval-ms=3600000",
        "auth.jwt-secret=integration-test-secret-integration-test-secret",
        "auth.required=true",
        "auth.signup-enabled=true",
})
@AutoConfigureMockMvc
class AccountSettingsIntegrationTest {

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
    AuthTokenService tokenService;
    @Autowired
    UserRepository userRepository;
    @Autowired
    UserSocialAccountRepository socialAccountRepository;
    @Autowired
    ProposalRepository proposalRepository;
    @Autowired
    AttemptRepository attemptRepository;
    @Autowired
    JdbcTemplate jdbc;

    private static String uniqueEmail() {
        return "a" + UUID.randomUUID().toString().substring(0, 8) + "@example.com";
    }

    private Cookie signup(String email, String password) throws Exception {
        MvcResult result = mvc.perform(post("/api/auth/signup").contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"name":"처음 이름","email":"%s","password":"%s","agreedToTerms":true}""".formatted(email, password)))
                .andExpect(status().isCreated())
                .andReturn();
        return result.getResponse().getCookie("captainq_auth");
    }

    private long createProposal(Cookie cookie) throws Exception {
        MvcResult result = mvc.perform(post("/api/proposals").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"title\":\"탈퇴 전 제안\"}"))
                .andExpect(status().isCreated())
                .andReturn();
        return ((Number) JsonPath.read(result.getResponse().getContentAsString(), "$.id")).longValue();
    }

    @Test
    void 로그인_안_했으면_계정_설정은_401() throws Exception {
        mvc.perform(patch("/api/auth/me").contentType(MediaType.APPLICATION_JSON).content("{\"name\":\"x\"}"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
        mvc.perform(put("/api/auth/me/password").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"abcd1234\",\"newPassword\":\"efgh5678\"}"))
                .andExpect(status().isUnauthorized());
        mvc.perform(delete("/api/auth/me")).andExpect(status().isUnauthorized());
    }

    @Test
    void 이름을_바꾸면_me에도_보임() throws Exception {
        Cookie cookie = signup(uniqueEmail(), "abcd1234");
        mvc.perform(patch("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"  새 이름  \"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.name").value("새 이름"))
                .andExpect(jsonPath("$.provider").value("EMAIL"));
        mvc.perform(get("/api/auth/me").cookie(cookie))
                .andExpect(jsonPath("$.name").value("새 이름"));

        mvc.perform(patch("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"   \"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_INPUT"));
        mvc.perform(patch("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"" + "가".repeat(51) + "\"}"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void 비밀번호를_바꾸면_새_비밀번호로만_로그인() throws Exception {
        String email = uniqueEmail();
        Cookie cookie = signup(email, "abcd1234");

        mvc.perform(put("/api/auth/me/password").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"wrong1234\",\"newPassword\":\"efgh5678\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("PASSWORD_MISMATCH"))
                .andExpect(jsonPath("$.message").value("비밀번호가 맞지 않아요"));
        mvc.perform(put("/api/auth/me/password").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"abcd1234\",\"newPassword\":\"onlyletters\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_INPUT"));

        mvc.perform(put("/api/auth/me/password").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"abcd1234\",\"newPassword\":\"efgh5678\"}"))
                .andExpect(status().isNoContent());

        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + email + "\",\"password\":\"abcd1234\"}"))
                .andExpect(status().isUnauthorized());
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + email + "\",\"password\":\"efgh5678\"}"))
                .andExpect(status().isOk());
    }

    @Test
    void 이메일_계정_탈퇴는_비밀번호를_확인하고_제안까지_지움() throws Exception {
        String email = uniqueEmail();
        Cookie cookie = signup(email, "abcd1234");
        long proposalId = createProposal(cookie);
        mvc.perform(post("/api/proposals/" + proposalId + "/attempts").cookie(cookie)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"videoSource\":\"UPLOAD\"}"))
                .andExpect(status().isCreated());

        mvc.perform(delete("/api/auth/me").cookie(cookie))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("PASSWORD_MISMATCH"));
        mvc.perform(delete("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"password\":\"wrong1234\"}"))
                .andExpect(status().isBadRequest());
        assertThat(proposalRepository.existsById(proposalId)).isTrue();

        MvcResult result = mvc.perform(delete("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"password\":\"abcd1234\"}"))
                .andExpect(status().isNoContent())
                .andReturn();
        Cookie cleared = result.getResponse().getCookie("captainq_auth");
        assertThat(cleared).isNotNull();
        assertThat(cleared.getMaxAge()).isZero();

        assertThat(userRepository.findByEmail(email)).isEmpty();
        assertThat(proposalRepository.existsById(proposalId)).isFalse();
        assertThat(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId)).isEmpty();

        // 남은 쿠키로 와도 계정이 없음 → 401 (쿠키를 지움)
        mvc.perform(get("/api/auth/me").cookie(cookie)).andExpect(status().isUnauthorized());
        mvc.perform(patch("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"유령\"}"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + email + "\",\"password\":\"abcd1234\"}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void 분석_중인_회차가_있으면_탈퇴를_막고_아무것도_안_지움() throws Exception {
        String email = uniqueEmail();
        Cookie cookie = signup(email, "abcd1234");
        long analyzing = createProposal(cookie); // 먼저 만든 제안 = 목록(최근 수정순)에서 나중에 지움
        MvcResult attempt = mvc.perform(post("/api/proposals/" + analyzing + "/attempts").cookie(cookie)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"videoSource\":\"UPLOAD\"}"))
                .andExpect(status().isCreated())
                .andReturn();
        long attemptId = ((Number) JsonPath.read(attempt.getResponse().getContentAsString(), "$.attemptId")).longValue();
        jdbc.update("update attempt set status = 'ANALYZING' where id = ?", attemptId);
        long other = createProposal(cookie); // 이 제안을 먼저 지운 뒤 막혀도 되돌려져야 함

        mvc.perform(delete("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"password\":\"abcd1234\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("ACCOUNT_ANALYZING"));

        assertThat(userRepository.findByEmail(email)).isPresent();
        assertThat(proposalRepository.existsById(analyzing)).isTrue();
        assertThat(proposalRepository.existsById(other)).isTrue();
        mvc.perform(get("/api/auth/me").cookie(cookie)).andExpect(status().isOk());
    }

    @Test
    void 구글_계정은_비밀번호를_못_바꾸고_비밀번호_없이_탈퇴() throws Exception {
        String email = uniqueEmail();
        User google = authService.loginWithSocial(new SocialProfile(AuthProvider.GOOGLE, "g-" + email, email, true, "구글"));
        Cookie cookie = new Cookie("captainq_auth", tokenService.issue(google.getId(), AuthProvider.GOOGLE));

        mvc.perform(patch("/api/auth/me").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"바꾼 구글\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.provider").value("GOOGLE"));
        mvc.perform(put("/api/auth/me/password").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"abcd1234\",\"newPassword\":\"efgh5678\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("PASSWORD_NOT_SET"));

        long proposalId = createProposal(cookie);
        mvc.perform(delete("/api/auth/me").cookie(cookie)).andExpect(status().isNoContent());

        assertThat(userRepository.findById(google.getId())).isEmpty();
        assertThat(socialAccountRepository.findByProviderAndProviderId(AuthProvider.GOOGLE, "g-" + email)).isEmpty();
        assertThat(proposalRepository.existsById(proposalId)).isFalse();
    }
}
