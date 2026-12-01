package com.captainq.coach.attempt;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 영상 분석 하루 한도를 임시 PostgreSQL에서 확인 (#139 지원 님 P1·P2).
 * 한도 2로 켜고, 시험마다 오늘 사용량과 선점을 비움. 동시 분석 한도(max-in-flight)는 크게 둬서 하루 한도만 봄. Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
class AnalysisDailyLimitTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    private static ConfigurableApplicationContext app;
    private static AttemptService attemptService;
    private static JdbcTemplate jdbc;

    @BeforeAll
    static void startBackend() {
        app = new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + POSTGRES.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--analysis.poll-interval-ms=3600000", // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
                        "--analysis.max-in-flight=100",
                        "--usage.daily-limit.analysis=2");
        attemptService = app.getBean(AttemptService.class);
        jdbc = app.getBean(JdbcTemplate.class);
    }

    @AfterAll
    static void stopBackend() {
        app.close();
    }

    @BeforeEach
    void clearToday() {
        jdbc.update("DELETE FROM daily_usage");
        jdbc.update("UPDATE attempt SET analysis_claimed_at = NULL, analysis_claim_token = NULL");
    }

    @Test
    void 만료된_선점의_늦은_성공은_저장되지_않아_한도를_넘지_않음() { // P1: 지원 님 재현 순서, 남은 자리 1
        app.getBean(DailyUsageLimiter.class).recordUsed(UsageFeature.ANALYSIS); // 오늘 1건 접수됨 → 한도 2에서 남은 자리 1
        Long a = saveUploadingAttempt();
        Long b = saveUploadingAttempt();
        Long videoA = saveVideo(a);
        Long videoB = saveVideo(b);

        AnalysisClaim claimA = attemptService.claimAnalysis(a);
        jdbc.update("UPDATE attempt SET analysis_claimed_at = analysis_claimed_at - INTERVAL '6 minutes' WHERE id = ?", a);
        AnalysisClaim claimB = attemptService.claimAnalysis(b); // A가 만료돼 마지막 자리를 B가 가져감
        attemptService.saveAnalysisStarted(b, claimB.token(), videoB, "videos/b/timeline.json", "rb");

        assertThatThrownBy(() -> attemptService.saveAnalysisStarted(a, claimA.token(), videoA, "videos/a/timeline.json", "ra"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ATTEMPT_INVALID_STATUS);
        assertThat(statusOf(a)).isEqualTo(AttemptStatus.UPLOADING);
        assertThat(statusOf(b)).isEqualTo(AttemptStatus.ANALYZING);
        assertThat(usedToday()).isEqualTo(2); // 한도 2를 넘지 않음
        // 다시 시작해도 오늘은 자리가 없음 (엔진이 A를 접수했다면 내일 같은 멱등 키로 같은 작업을 받음)
        assertThatThrownBy(() -> attemptService.claimAnalysis(a))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ANALYSIS_DAILY_LIMIT);
    }

    @Test
    void 접수_확정은_한도를_세는_동안_기다려서_마지막_자리를_막지_않음() throws Exception { // P2: 사용 0 + 선점 1(C), 한도 2
        Long c = saveUploadingAttempt();
        Long d = saveUploadingAttempt();
        Long videoC = saveVideo(c);
        AnalysisClaim claimC = attemptService.claimAnalysis(c);

        TransactionTemplate tx = new TransactionTemplate(app.getBean(PlatformTransactionManager.class));
        AttemptRepository attemptRepository = app.getBean(AttemptRepository.class);
        CountDownLatch locked = new CountDownLatch(1);
        CountDownLatch unlock = new CountDownLatch(1);
        ExecutorService pool = Executors.newFixedThreadPool(3);
        try {
            // 다른 분석 시작이 한도를 세는 중이라고 침: 분석 시작 잠금을 잡고 기다림
            Future<?> holder = pool.submit(() -> tx.executeWithoutResult(status -> {
                attemptRepository.lockAnalysisStart(AttemptService.ANALYSIS_START_LOCK);
                locked.countDown();
                await(unlock);
            }));
            assertThat(locked.await(10, TimeUnit.SECONDS)).isTrue();

            Future<?> confirmC = pool.submit(() ->
                    attemptService.saveAnalysisStarted(c, claimC.token(), videoC, "videos/c/timeline.json", "rc"));
            Future<AnalysisClaim> claimD = pool.submit(() -> attemptService.claimAnalysis(d));
            Thread.sleep(500);
            assertThat(confirmC.isDone()).isFalse(); // 잠금이 풀릴 때까지 C의 접수 확정이 끼어들지 않음

            unlock.countDown();
            holder.get(10, TimeUnit.SECONDS);
            confirmC.get(10, TimeUnit.SECONDS);
            assertThat(claimD.get(10, TimeUnit.SECONDS).claimed()).isTrue(); // 실제 점유 1(C) → D는 받아야 함
        } finally {
            unlock.countDown();
            pool.shutdownNow();
        }
        assertThat(statusOf(c)).isEqualTo(AttemptStatus.ANALYZING);
        assertThat(usedToday()).isEqualTo(1);
    }

    @Test
    void 회차를_만들기_전에_오늘_자리가_없으면_429이고_거절_수가_남음() { // #139 인서 님 1
        app.getBean(DailyUsageLimiter.class).recordUsed(UsageFeature.ANALYSIS);
        app.getBean(DailyUsageLimiter.class).recordUsed(UsageFeature.ANALYSIS);
        Long proposalId = app.getBean(ProposalRepository.class).save(Proposal.builder().title("한도 시험").build()).getId();

        assertThatThrownBy(() -> attemptService.checkAnalysisRoom(proposalId))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ANALYSIS_DAILY_LIMIT);
        assertThat(jdbc.queryForObject("SELECT rejected FROM daily_usage WHERE usage_date = ? AND feature = 'ANALYSIS'",
                Integer.class, today())).isEqualTo(1); // 예외로 끝나도 거절 기록은 남음 (noRollbackFor)
    }

    private static Long saveUploadingAttempt() {
        Proposal proposal = app.getBean(ProposalRepository.class).save(Proposal.builder().title("한도 시험").build());
        return app.getBean(AttemptRepository.class).save(Attempt.uploaded(proposal, 1)).getId();
    }

    private static Long saveVideo(Long attemptId) {
        Attempt attempt = app.getBean(AttemptRepository.class).findById(attemptId).orElseThrow();
        return app.getBean(VideoRepository.class).save(Video.requested(attempt, "video/mp4", 100)).getId();
    }

    private static AttemptStatus statusOf(Long attemptId) {
        return app.getBean(AttemptRepository.class).findById(attemptId).orElseThrow().getStatus();
    }

    private static int usedToday() {
        List<Integer> used = jdbc.queryForList("SELECT used FROM daily_usage WHERE usage_date = ? AND feature = 'ANALYSIS'",
                Integer.class, today());
        return used.isEmpty() ? 0 : used.getFirst();
    }

    private static LocalDate today() {
        return LocalDate.now(ZoneId.of("Asia/Seoul"));
    }

    private static void await(CountDownLatch latch) {
        try {
            latch.await(10, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
