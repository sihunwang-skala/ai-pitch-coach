package com.captainq.coach.global.usage;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 하루 사용량 한도를 임시 PostgreSQL에서 확인 (V3 daily_usage 표, 11/30 지원 님 기준).
 * 한도는 작게 바꿔서 켬 (코치 2·자동 추출 0). 영상 분석 한도는 AnalysisDailyLimitTest. 시험마다 다른 날짜를 써서 서로 섞이지 않게 함. Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
class DailyUsageLimiterTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    private static ConfigurableApplicationContext app;
    private static DailyUsageLimiter limiter;

    @BeforeAll
    static void startBackend() {
        app = new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + POSTGRES.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--analysis.poll-interval-ms=3600000", // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
                        "--usage.daily-limit.coach=2",
                        "--usage.account-daily-limit.coach=1",
                        "--usage.daily-limit.key-message-auto=0");
        limiter = app.getBean(DailyUsageLimiter.class);
    }

    @AfterAll
    static void stopBackend() {
        app.close();
    }

    @Test
    void 동시에_와도_한도까지만_쓰고_나머지는_거절_수로_남김() throws Exception {
        LocalDate day = LocalDate.of(2026, 1, 1);

        // 4개: DB 연결 풀이 5개라(hikari maximum-pool-size) 하나는 남겨 둠
        List<Object> results = runAtOnce(4, () -> limiter.use(UsageFeature.COACH, day));

        assertThat(results).filteredOn(r -> r instanceof LocalDate).hasSize(2);
        assertThat(results).filteredOn(r -> r instanceof BusinessException e
                && e.getErrorCode() == ErrorCode.COACH_DAILY_LIMIT).hasSize(2);
        assertThat(limiter.usedOn(UsageFeature.COACH, day)).isEqualTo(2);
        assertThat(rejectedOn(UsageFeature.COACH, day)).isEqualTo(2);
    }

    @Test
    void 돌려주면_다시_쓸_수_있음() {
        LocalDate day = LocalDate.of(2026, 1, 2);
        limiter.use(UsageFeature.COACH, day);
        limiter.use(UsageFeature.COACH, day);

        limiter.refund(UsageFeature.COACH, day); // 엔진이 답을 못 줌

        assertThat(limiter.usedOn(UsageFeature.COACH, day)).isEqualTo(1);
        limiter.use(UsageFeature.COACH, day);
        assertThat(limiter.usedOn(UsageFeature.COACH, day)).isEqualTo(2);
    }

    @Test
    void 다음_날은_처음부터() {
        LocalDate day = LocalDate.of(2026, 1, 3);
        limiter.use(UsageFeature.COACH, day);
        limiter.use(UsageFeature.COACH, day);
        assertThatThrownBy(() -> limiter.use(UsageFeature.COACH, day)).isInstanceOf(BusinessException.class);

        limiter.use(UsageFeature.COACH, day.plusDays(1));

        assertThat(limiter.usedOn(UsageFeature.COACH, day.plusDays(1))).isEqualTo(1);
    }

    @Test
    void 한도가_0이면_첫_요청부터_막음() {
        LocalDate day = LocalDate.of(2026, 1, 4);

        assertThatThrownBy(() -> limiter.use(UsageFeature.KEY_MESSAGE_AUTO, day))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.KEY_MESSAGE_DAILY_LIMIT);
        assertThat(limiter.usedOn(UsageFeature.KEY_MESSAGE_AUTO, day)).isZero();
    }

    @Test
    void 시간_초과로_실패하면_돌려주지_않고_다른_실패는_돌려줌() { // 시간 초과는 엔진이 계속 만들고 있음 (#139 인서 님 2)
        LocalDate day = LocalDate.of(2026, 1, 5);
        limiter.use(UsageFeature.COACH, day);
        limiter.use(UsageFeature.COACH, day);

        limiter.refundIfNotRunning(UsageFeature.COACH, day, new BusinessException(ErrorCode.ENGINE_TIMEOUT));
        assertThat(limiter.usedOn(UsageFeature.COACH, day)).isEqualTo(2);

        limiter.refundIfNotRunning(UsageFeature.COACH, day, new BusinessException(ErrorCode.COACH_UNAVAILABLE));
        assertThat(limiter.usedOn(UsageFeature.COACH, day)).isEqualTo(1);
    }

    @Test
    void accountExhaustionLeavesTeamUsageAvailableToOtherAccounts() {
        var context = org.springframework.security.core.context.SecurityContextHolder.getContext();
        try {
            context.setAuthentication(org.springframework.security.authentication.UsernamePasswordAuthenticationToken.authenticated(
                    new com.captainq.coach.auth.AuthPrincipal(701L, com.captainq.coach.auth.AuthProvider.EMAIL),
                    null, List.of()));
            LocalDate day = limiter.use(UsageFeature.COACH);
            assertThatThrownBy(() -> limiter.use(UsageFeature.COACH))
                    .isInstanceOf(BusinessException.class).hasMessage("이 계정의 오늘 AI 사용 한도를 모두 썼어요");
            assertThat(limiter.usedOn(UsageFeature.COACH, day)).isEqualTo(1);

            context.setAuthentication(org.springframework.security.authentication.UsernamePasswordAuthenticationToken.authenticated(
                    new com.captainq.coach.auth.AuthPrincipal(702L, com.captainq.coach.auth.AuthProvider.EMAIL),
                    null, List.of()));
            limiter.use(UsageFeature.COACH);
            assertThat(limiter.usedOn(UsageFeature.COACH, day)).isEqualTo(2);
        } finally {
            org.springframework.security.core.context.SecurityContextHolder.clearContext();
        }
    }

    private static int rejectedOn(UsageFeature feature, LocalDate day) {
        List<Integer> rejected = app.getBean(JdbcTemplate.class).queryForList(
                "SELECT rejected FROM daily_usage WHERE usage_date = ? AND feature = ?", Integer.class, day, feature.name());
        return rejected.isEmpty() ? 0 : rejected.getFirst();
    }

    // count개 요청을 같은 순간에 출발시키고, 결과(돌려준 값 또는 던진 예외)를 모음
    private static List<Object> runAtOnce(int count, java.util.concurrent.Callable<Object> task) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(count);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<Object>> futures = new ArrayList<>();
        for (int i = 0; i < count; i++) {
            futures.add(pool.submit(() -> {
                start.await();
                try {
                    return task.call();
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
}
