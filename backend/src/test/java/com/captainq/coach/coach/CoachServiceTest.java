package com.captainq.coach.coach;

import com.captainq.coach.attempt.AttemptService;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// AI 코치 질문 — 하루 한도(팀 전체)는 물을 수 있는 리포트일 때만 세고, 엔진이 답을 못 주면 돌려줌
class CoachServiceTest {

    private static final LocalDate DAY = LocalDate.of(2026, 12, 1);

    private final AttemptService attemptService = mock(AttemptService.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final DailyUsageLimiter dailyUsageLimiter = mock(DailyUsageLimiter.class);
    private final CoachService service = new CoachService(attemptService, engineClient, dailyUsageLimiter);

    @Test
    void 아직_분석_중인_리포트면_한도에서_세지_않음() {
        when(attemptService.getReportEngineId(7L, 3L)).thenThrow(new BusinessException(ErrorCode.REPORT_NOT_READY));

        assertError(() -> service.ask(7L, 3L, "속도는 어땠어?"), ErrorCode.REPORT_NOT_READY);
        verify(dailyUsageLimiter, never()).use(any());
    }

    @Test
    void 오늘_질문_한도를_다_썼으면_엔진에_묻지_않음() {
        when(attemptService.getReportEngineId(7L, 3L)).thenReturn("r1");
        when(dailyUsageLimiter.use(UsageFeature.COACH)).thenThrow(new BusinessException(ErrorCode.COACH_DAILY_LIMIT));

        assertError(() -> service.ask(7L, 3L, "속도는 어땠어?"), ErrorCode.COACH_DAILY_LIMIT);
        verify(engineClient, never()).askCoach(anyString(), anyString());
    }

    @Test
    void 엔진이_답을_못_주면_잡아_둔_한_번을_돌려줌() {
        when(attemptService.getReportEngineId(7L, 3L)).thenReturn("r1");
        when(dailyUsageLimiter.use(UsageFeature.COACH)).thenReturn(DAY);
        when(engineClient.askCoach("r1", "속도는 어땠어?")).thenThrow(new BusinessException(ErrorCode.COACH_UNAVAILABLE));

        assertError(() -> service.ask(7L, 3L, "  속도는 어땠어?  "), ErrorCode.COACH_UNAVAILABLE);
        verify(dailyUsageLimiter).refundIfNotRunning(eq(UsageFeature.COACH), eq(DAY), any());
    }

    private void assertError(Runnable call, ErrorCode expected) {
        assertThatThrownBy(call::run)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode")
                .isEqualTo(expected);
    }
}
