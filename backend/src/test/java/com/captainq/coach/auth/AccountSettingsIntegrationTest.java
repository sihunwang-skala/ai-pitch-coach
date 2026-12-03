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
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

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
        "auth.jwt-secret=" + AccountSettingsIntegrationTest.SECRET,
        "auth.required=true",
        "auth.signup-enabled=true",
})
@AutoConfigureMockMvc
class AccountSettingsIntegrationTest {

    static final String SECRET = "integration-test-secret-integration-test-secret";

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
    @Autowired
    AccountService accountService;
    @Autowired
    PasswordEncoder passwordEncoder;
    @Autowired
    PlatformTransactionManager transactionManager;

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

    private Cookie login(String email, String password) throws Exception {
        MvcResult result = mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"%s\",\"password\":\"%s\"}".formatted(email, password)))
                .andExpect(status().isOk())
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
        Cookie cookie = new Cookie("captainq_auth", tokenService.issue(google.getId(), AuthProvider.GOOGLE, google.getTokenVersion()));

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

    // ── 다른 기기의 로그인도 서버에서 끝남 (#371 리뷰) ──

    private static void assertCleared(MvcResult result) {
        Cookie cleared = result.getResponse().getCookie("captainq_auth");
        assertThat(cleared).isNotNull();
        assertThat(cleared.getMaxAge()).isZero();
    }

    @Test
    void 한_기기에서_탈퇴하면_다른_기기의_쿠키도_보호_API에서_거절() throws Exception {
        String email = uniqueEmail();
        Cookie phone = signup(email, "abcd1234");
        Cookie laptop = login(email, "abcd1234");
        mvc.perform(get("/api/proposals").cookie(laptop)).andExpect(status().isOk());

        mvc.perform(delete("/api/auth/me").cookie(phone).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"password\":\"abcd1234\"}"))
                .andExpect(status().isNoContent());

        MvcResult rejected = mvc.perform(get("/api/proposals").cookie(laptop))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"))
                .andReturn();
        assertCleared(rejected);
        assertCleared(mvc.perform(get("/api/auth/me").cookie(laptop)).andExpect(status().isUnauthorized()).andReturn());
        mvc.perform(post("/api/proposals").cookie(laptop).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"title\":\"탈퇴 뒤\"}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void 비밀번호를_바꾸면_다른_기기는_끝나고_바꾼_기기는_새_쿠키로_이어짐() throws Exception {
        String email = uniqueEmail();
        Cookie phone = signup(email, "abcd1234");
        Cookie laptop = login(email, "abcd1234");

        MvcResult changed = mvc.perform(put("/api/auth/me/password").cookie(phone).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"abcd1234\",\"newPassword\":\"efgh5678\"}"))
                .andExpect(status().isNoContent())
                .andReturn();
        Cookie renewed = changed.getResponse().getCookie("captainq_auth");
        assertThat(renewed).isNotNull();
        assertThat(renewed.getMaxAge()).isPositive();
        assertThat(renewed.getValue()).isNotEqualTo(phone.getValue());

        assertCleared(mvc.perform(get("/api/proposals").cookie(laptop)).andExpect(status().isUnauthorized()).andReturn());
        mvc.perform(get("/api/proposals").cookie(phone)).andExpect(status().isUnauthorized()); // 바꾸기 전 쿠키 값
        mvc.perform(get("/api/proposals").cookie(renewed)).andExpect(status().isOk());
        mvc.perform(get("/api/auth/me").cookie(renewed))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.email").value(email));

        // 다른 기기는 새 비밀번호로 다시 로그인하면 됨
        mvc.perform(get("/api/proposals").cookie(login(email, "efgh5678"))).andExpect(status().isOk());
        mvc.perform(get("/api/proposals").cookie(renewed)).andExpect(status().isOk());
    }

    @Test
    void 판을_넣기_전에_발급한_쿠키는_통과하고_비밀번호를_바꾸면_끝남() throws Exception {
        String email = uniqueEmail();
        Cookie fresh = signup(email, "abcd1234");
        long userId = userRepository.findByEmail(email).orElseThrow().getId();
        Cookie legacy = new Cookie("captainq_auth", AuthTokenServiceTest.legacyToken(SECRET, userId));

        mvc.perform(get("/api/proposals").cookie(legacy)).andExpect(status().isOk());
        mvc.perform(get("/api/auth/me").cookie(legacy)).andExpect(status().isOk());

        mvc.perform(put("/api/auth/me/password").cookie(fresh).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"abcd1234\",\"newPassword\":\"efgh5678\"}"))
                .andExpect(status().isNoContent());
        mvc.perform(get("/api/proposals").cookie(legacy)).andExpect(status().isUnauthorized());
    }

    // ── 계정 갱신이 겹쳐도 끝난 쿠키가 되살아나지 않음 (#371 재리뷰) ──

    private static final long WAIT_SECONDS = 30;

    /**
     * first를 한 트랜잭션 안에서 실행하고 커밋하기 전에 멈춘 채, second를 다른 스레드에서 시작.
     * second가 사용자 줄 잠금을 기다리는 것(pg_stat_activity의 Lock 대기)을 본 뒤에야 first를 커밋시키고 둘 다 끝날 때까지 기다림
     */
    private void overlap(Runnable first, Runnable second) throws Exception {
        CountDownLatch firstHolds = new CountDownLatch(1);
        CountDownLatch releaseFirst = new CountDownLatch(1);
        ExecutorService pool = Executors.newFixedThreadPool(2);
        try {
            Future<?> firstDone = pool.submit(() -> new TransactionTemplate(transactionManager).executeWithoutResult(tx -> {
                first.run();
                firstHolds.countDown();
                try {
                    if (!releaseFirst.await(WAIT_SECONDS, TimeUnit.SECONDS)) {
                        throw new IllegalStateException("앞 트랜잭션을 놓아 주지 않음");
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new IllegalStateException(e);
                }
            }));
            if (!firstHolds.await(WAIT_SECONDS, TimeUnit.SECONDS)) {
                firstDone.get(1, TimeUnit.SECONDS); // 앞 트랜잭션의 예외를 그대로 보임
            }
            Future<?> secondDone = pool.submit(second);

            awaitUserRowLockWait();
            assertThat(secondDone.isDone()).as("뒤 요청은 앞 트랜잭션이 커밋할 때까지 기다려야 함").isFalse();

            releaseFirst.countDown();
            firstDone.get(WAIT_SECONDS, TimeUnit.SECONDS);
            secondDone.get(WAIT_SECONDS, TimeUnit.SECONDS);
        } finally {
            releaseFirst.countDown();
            pool.shutdownNow();
        }
    }

    // 다른 연결이 users 줄 잠금을 기다리는지 (넉넉히 30초까지 살펴봄)
    private void awaitUserRowLockWait() throws InterruptedException {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(WAIT_SECONDS);
        while (System.nanoTime() < deadline) {
            Integer waiting = jdbc.queryForObject("""
                    select count(*) from pg_stat_activity
                    where datname = current_database() and pid <> pg_backend_pid()
                      and wait_event_type = 'Lock' and query ilike '%users%'""", Integer.class);
            if (waiting != null && waiting > 0) {
                return;
            }
            Thread.sleep(50);
        }
        throw new AssertionError("뒤 요청이 사용자 줄 잠금을 기다리지 않음");
    }

    // 비밀번호 바꾸기를 실제 API(PUT /api/auth/me/password)로 보내고, 응답이 이 기기에 다시 준 쿠키를 보관
    private Runnable changePasswordViaApi(Cookie cookie, AtomicReference<Cookie> renewed) {
        return () -> {
            try {
                MvcResult result = mvc.perform(put("/api/auth/me/password").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                                .content("{\"currentPassword\":\"abcd1234\",\"newPassword\":\"efgh5678\"}"))
                        .andExpect(status().isNoContent())
                        .andReturn();
                renewed.set(result.getResponse().getCookie("captainq_auth"));
            } catch (Exception e) {
                throw new IllegalStateException(e);
            }
        };
    }

    private void assertPasswordChangeKept(String email, long userId, String expectedName, Cookie renewed,
                                          Cookie... oldCookies) throws Exception {
        assertThat(jdbc.queryForObject("select token_version from users where id = ?", Integer.class, userId)).isEqualTo(1);
        assertThat(jdbc.queryForObject("select name from users where id = ?", String.class, userId)).isEqualTo(expectedName);
        String hash = jdbc.queryForObject("select password_hash from users where id = ?", String.class, userId);
        assertThat(passwordEncoder.matches("efgh5678", hash)).isTrue();

        // 비밀번호를 바꾼 기기는 응답으로 받은 쿠키 그대로 (다시 로그인하지 않고) 이어짐
        assertThat(renewed).isNotNull();
        assertThat(renewed.getMaxAge()).isPositive();
        mvc.perform(get("/api/auth/me").cookie(renewed))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.email").value(email))
                .andExpect(jsonPath("$.name").value(expectedName));

        for (Cookie old : oldCookies) {
            assertCleared(mvc.perform(get("/api/proposals").cookie(old)).andExpect(status().isUnauthorized()).andReturn());
            mvc.perform(get("/api/auth/me").cookie(old)).andExpect(status().isUnauthorized());
        }
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + email + "\",\"password\":\"abcd1234\"}"))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/auth/me").cookie(login(email, "efgh5678")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.name").value(expectedName));
    }

    @Test
    void 이름_바꾸기가_먼저_읽으면_비밀번호_바꾸기는_그_커밋을_기다림() throws Exception {
        String email = uniqueEmail();
        Cookie phone = signup(email, "abcd1234");
        Cookie laptop = login(email, "abcd1234");
        long userId = userRepository.findByEmail(email).orElseThrow().getId();

        // 이름 바꾸기가 예전 줄을 읽은 채 멈춘 사이 비밀번호 바꾸기가 와도 먼저 커밋하지 못하고, 뒤에서 이름이 바뀐 줄 위에 씀
        AtomicReference<Cookie> renewed = new AtomicReference<>();
        overlap(() -> accountService.updateName(userId, "겹친 이름"), changePasswordViaApi(phone, renewed));

        assertPasswordChangeKept(email, userId, "겹친 이름", renewed.get(), phone, laptop);
    }

    @Test
    void 비밀번호_바꾸기가_먼저_잠그면_이름_바꾸기는_새_값을_읽고_마지막에_커밋해도_되돌리지_않음() throws Exception {
        String email = uniqueEmail();
        Cookie phone = signup(email, "abcd1234");
        Cookie laptop = login(email, "abcd1234");
        long userId = userRepository.findByEmail(email).orElseThrow().getId();

        // 이름 바꾸기가 마지막에 커밋하는 순서 — 예전 비밀번호·쿠키 판으로 덮어쓰면 끝난 쿠키가 되살아남
        AtomicReference<Cookie> renewed = new AtomicReference<>();
        overlap(changePasswordViaApi(phone, renewed), () -> accountService.updateName(userId, "나중 이름"));

        assertPasswordChangeKept(email, userId, "나중 이름", renewed.get(), phone, laptop);
    }
}
