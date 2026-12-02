package com.captainq.coach.script;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineScriptRewrite;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.script.dto.ScriptRewriteMode;
import com.captainq.coach.script.dto.ScriptSlideResponse;
import org.assertj.core.api.ThrowableAssert;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// AI로 고치기 — 하루 한도는 고칠 수 있는 장일 때만 세고, 엔진이 못 고치면 돌려줌. 근거에 없는 숫자가 남은 글은 버림
class ScriptRewriteServiceTest {

    private static final LocalDate DAY = LocalDate.of(2026, 12, 2);

    private final ScriptService scriptService = mock(ScriptService.class);
    private final EngineProjectLinker engineProjectLinker = mock(EngineProjectLinker.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final DailyUsageLimiter dailyUsageLimiter = mock(DailyUsageLimiter.class);
    private final ScriptRewriteService service =
            new ScriptRewriteService(scriptService, engineProjectLinker, engineClient, dailyUsageLimiter);

    @Test
    void 저장된_글을_자료를_맞춘_뒤_엔진에_보내고_고친_장을_돌려줌() {
        when(scriptService.getSlideText(7L, 3)).thenReturn("지금 글");
        when(dailyUsageLimiter.use(UsageFeature.SCRIPT_REWRITE)).thenReturn(DAY);
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.rewriteScriptSlide("p1", 3, "지금 글", "SHORTER"))
                .thenReturn(new EngineScriptRewrite("  고친 글  ", List.of()));
        ScriptSlideResponse preview = new ScriptSlideResponse(3, "제목", null, null, "고친 글", true, 1, null, 0);
        when(scriptService.previewRewritten(7L, 3, "고친 글")).thenReturn(preview);

        assertThat(service.rewrite(7L, 3, ScriptRewriteMode.SHORTER)).isEqualTo(preview);
        verify(dailyUsageLimiter, never()).refundIfNotRunning(any(), any(), any());
    }

    @Test
    void 없는_장이면_한도를_쓰지_않음() {
        when(scriptService.getSlideText(7L, 99)).thenThrow(new BusinessException(ErrorCode.SCRIPT_SLIDE_NOT_FOUND));

        assertError(() -> service.rewrite(7L, 99, ScriptRewriteMode.REWRITE), ErrorCode.SCRIPT_SLIDE_NOT_FOUND);
        verify(dailyUsageLimiter, never()).use(any());
    }

    @Test
    void 빈_글은_다시_쓰기만_되고_더_짧게는_한도를_쓰기_전에_400() {
        when(scriptService.getSlideText(7L, 3)).thenReturn("  ");

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.SHORTER), ErrorCode.SCRIPT_REWRITE_EMPTY);
        verify(dailyUsageLimiter, never()).use(any());
    }

    @Test
    void 오늘_한도를_다_썼으면_엔진을_부르지_않음() {
        when(scriptService.getSlideText(7L, 3)).thenReturn("지금 글");
        when(dailyUsageLimiter.use(UsageFeature.SCRIPT_REWRITE))
                .thenThrow(new BusinessException(ErrorCode.SCRIPT_REWRITE_DAILY_LIMIT));

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.TONE), ErrorCode.SCRIPT_REWRITE_DAILY_LIMIT);
        verify(engineClient, never()).rewriteScriptSlide(anyString(), anyInt(), anyString(), anyString());
    }

    @Test
    void 엔진이_못_고치면_잡아_둔_한_번을_돌려줌() {
        when(scriptService.getSlideText(7L, 3)).thenReturn("지금 글");
        when(dailyUsageLimiter.use(UsageFeature.SCRIPT_REWRITE)).thenReturn(DAY);
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.rewriteScriptSlide("p1", 3, "지금 글", "TONE"))
                .thenThrow(new BusinessException(ErrorCode.SCRIPT_REWRITE_UNAVAILABLE));

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.TONE), ErrorCode.SCRIPT_REWRITE_UNAVAILABLE);
        verify(dailyUsageLimiter).refundIfNotRunning(eq(UsageFeature.SCRIPT_REWRITE), eq(DAY), any());
    }

    @Test
    void 근거에_없는_숫자가_남으면_고친_글을_버림() {
        when(scriptService.getSlideText(7L, 3)).thenReturn("지금 글");
        when(dailyUsageLimiter.use(UsageFeature.SCRIPT_REWRITE)).thenReturn(DAY);
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.rewriteScriptSlide("p1", 3, "지금 글", "REWRITE"))
                .thenReturn(new EngineScriptRewrite("500통 줄어듭니다", List.of(500.0)));

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.REWRITE), ErrorCode.SCRIPT_REWRITE_UNVERIFIED_NUMBER);
        verify(scriptService, never()).previewRewritten(anyLong(), anyInt(), anyString());
    }

    @Test
    void 저장_상한보다_긴_글은_잘라서_돌려줌() {
        when(scriptService.getSlideText(7L, 3)).thenReturn("지금 글");
        when(dailyUsageLimiter.use(UsageFeature.SCRIPT_REWRITE)).thenReturn(DAY);
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.rewriteScriptSlide("p1", 3, "지금 글", "REWRITE"))
                .thenReturn(new EngineScriptRewrite("가".repeat(ScriptSlide.MAX_TEXT_LENGTH + 10), null));

        service.rewrite(7L, 3, ScriptRewriteMode.REWRITE);
        verify(scriptService).previewRewritten(7L, 3, "가".repeat(ScriptSlide.MAX_TEXT_LENGTH));
    }

    private static void assertError(ThrowableAssert.ThrowingCallable call, ErrorCode expected) {
        assertThatThrownBy(call)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(expected);
    }
}
