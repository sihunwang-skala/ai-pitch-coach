package com.captainq.coach.attempt;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 분석 시작 선점이 동시에 들어와도 DB에서 지켜지는지 임시 PostgreSQL에서 확인 (지원 님 사용량 제한 1번).
 * 요청 여러 개를 같은 순간에 출발시킴 (CountDownLatch). Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
class AnalysisClaimConcurrencyTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    private static ConfigurableApplicationContext app;

    @BeforeAll
    static void startBackend() {
        app = new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + POSTGRES.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--analysis.poll-interval-ms=3600000", // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
                        "--analysis.max-in-flight=2");
    }

    @AfterAll
    static void stopBackend() {
        app.close();
    }

    @Test
    void 같은_회차_요청이_동시에_와도_한_요청만_선점() throws Exception {
        Long attemptId = saveUploadingAttempt();
        AttemptService attemptService = app.getBean(AttemptService.class);

        // 4개: DB 연결 풀이 5개라(hikari maximum-pool-size) 하나는 남겨 둠
        List<Object> results = runAtOnce(4, () -> attemptService.claimAnalysis(attemptId));

        assertThat(results).filteredOn(r -> r instanceof AnalysisClaim c && c.claimed()).hasSize(1);
        assertThat(results).filteredOn(r -> r instanceof AnalysisClaim c && !c.claimed()).hasSize(3); // 나머지는 지금 상태만
        // 다음 시험이 진행 중 1건으로 세지 않게 선점을 풀어 둠 (선점한 요청의 표시로)
        results.stream().filter(r -> r instanceof AnalysisClaim c && c.claimed())
                .forEach(r -> attemptService.releaseAnalysisClaim(attemptId, ((AnalysisClaim) r).token()));
    }

    @Test
    void 다른_회차_세_개가_동시에_와도_팀_전체_2건까지만() throws Exception {
        List<Long> attemptIds = List.of(saveUploadingAttempt(), saveUploadingAttempt(), saveUploadingAttempt());
        AttemptService attemptService = app.getBean(AttemptService.class);

        List<Object> results = runAtOnce(3, index -> attemptService.claimAnalysis(attemptIds.get(index)));

        assertThat(results).filteredOn(r -> r instanceof AnalysisClaim c && c.claimed()).hasSize(2);
        assertThat(results).filteredOn(r -> r instanceof BusinessException e
                && e.getErrorCode() == ErrorCode.ANALYSIS_QUEUE_FULL).hasSize(1);
        for (int i = 0; i < results.size(); i++) { // 결과는 요청 순서대로라 회차와 짝이 맞음
            if (results.get(i) instanceof AnalysisClaim c && c.claimed()) {
                attemptService.releaseAnalysisClaim(attemptIds.get(i), c.token());
            }
        }
    }

    // 제안마다 회차 하나 (UPLOADING)
    private static Long saveUploadingAttempt() {
        Proposal proposal = app.getBean(ProposalRepository.class).save(Proposal.builder().title("동시성 시험").build());
        return app.getBean(AttemptRepository.class).save(Attempt.uploaded(proposal, 1)).getId();
    }

    private static List<Object> runAtOnce(int count, Callable<Object> task) throws Exception {
        return runAtOnce(count, index -> task.call());
    }

    // count개 요청을 같은 순간에 출발시키고, 결과(돌려준 값 또는 던진 예외)를 모음
    private static List<Object> runAtOnce(int count, IndexedTask task) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(count);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<Object>> futures = new ArrayList<>();
        for (int i = 0; i < count; i++) {
            int index = i;
            futures.add(pool.submit(() -> {
                start.await();
                try {
                    return task.run(index);
                } catch (BusinessException e) {
                    return e;
                }
            }));
        }
        start.countDown();
        List<Object> results = new ArrayList<>();
        for (Future<Object> future : futures) {
            results.add(future.get());
        }
        pool.shutdown();
        return results;
    }

    @FunctionalInterface
    private interface IndexedTask {
        Object run(int index) throws Exception;
    }
}
