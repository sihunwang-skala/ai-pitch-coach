package com.captainq.coach.global.usage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.jdbc.core.JdbcTemplate;

import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

// 돌려주기가 DB 오류로 실패해도 원래 엔진 오류를 덮지 않음 (#139 인서 님 4)
class DailyUsageLimiterRefundTest {

    private final JdbcTemplate jdbcTemplate = mock(JdbcTemplate.class);
    private final DailyUsageLimiter limiter = new DailyUsageLimiter(jdbcTemplate, new DailyLimitProperties(20, 30, 100, 100),
            mock(com.captainq.coach.proposal.ProposalAccess.class), mock(AccountUsageLimiter.class));

    @Test
    void 돌려주기가_DB_오류여도_던지지_않음() {
        when(jdbcTemplate.update(anyString(), any(Object[].class)))
                .thenThrow(new DataAccessResourceFailureException("DB 연결 끊김"));

        assertThatCode(() -> limiter.refundIfNotRunning(UsageFeature.COACH, LocalDate.of(2026, 12, 1),
                new BusinessException(ErrorCode.COACH_UNAVAILABLE)))
                .doesNotThrowAnyException();
    }
}
