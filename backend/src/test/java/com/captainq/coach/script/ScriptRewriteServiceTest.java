package com.captainq.coach.script;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineScriptRewrite;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.script.dto.ScriptRewriteMode;
import com.captainq.coach.script.dto.ScriptRewriteResponse;
import com.captainq.coach.script.dto.ScriptSlideResponse;
import org.assertj.core.api.ThrowableAssert;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;

import java.time.LocalDate;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.argThat;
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
                .thenReturn(new EngineScriptRewrite("  고친 글  ", List.of(), List.of(), 0.6, List.of()));
        ScriptSlideResponse preview = new ScriptSlideResponse(3, "제목", null, null, "고친 글", true, 1, null, 0);
        when(scriptService.previewRewritten(7L, 3, "고친 글")).thenReturn(preview);

        assertThat(service.rewrite(7L, 3, ScriptRewriteMode.SHORTER))
                .isEqualTo(ScriptRewriteResponse.of(preview, false, false));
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
                .thenReturn(new EngineScriptRewrite("500통 줄어듭니다", List.of("500통"), List.of(), null, List.of()));

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.REWRITE), ErrorCode.SCRIPT_REWRITE_UNVERIFIED_NUMBER);
        verify(scriptService, never()).previewRewritten(anyLong(), anyInt(), anyString());
    }

    @Test
    void 표시가_빠진_글은_버림() { // #266 은주 2: [동작]·끊어 읽기가 빠지면 리허설 동작 판정이 없어짐
        givenEngineReturns("REWRITE", new EngineScriptRewrite("고친 글", List.of(), List.of("[손바닥 펼침]"), null, List.of()));

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.REWRITE), ErrorCode.SCRIPT_REWRITE_MISSING_MARKS);
        verify(scriptService, never()).previewRewritten(anyLong(), anyInt(), anyString());
    }

    @Test
    void 숫자의_조건이나_뜻이_바뀐_글은_버리고_503() { // W3 C7: changed_conditions가 비어 있지 않으면 거절
        givenEngineReturns("REWRITE",
                new EngineScriptRewrite("기준 30%를 달성했습니다", List.of(), List.of(), null, List.of("기준 → 달성")));

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.REWRITE), ErrorCode.SCRIPT_REWRITE_CHANGED_MEANING);
        verify(scriptService, never()).previewRewritten(anyLong(), anyInt(), anyString());
        // 뜻 검사가 같은 뜻의 바꿔 말하기도 거절할 수 있어서(W9 F6) 사용자가 하루 한도를 헛되이 쓰지 않게 돌려줌 (W9 F7)
        verify(dailyUsageLimiter).refundIfNotRunning(eq(UsageFeature.SCRIPT_REWRITE), eq(DAY),
                argThat(e -> e instanceof BusinessException b && b.getErrorCode() == ErrorCode.SCRIPT_REWRITE_CHANGED_MEANING));
    }

    @Test
    void 바뀐_조건이_없거나_칸이_없는_옛_응답이면_고친_글을_줌() { // 엔진 W-E2 전 응답에는 changed_conditions가 없음 → null
        when(scriptService.previewRewritten(7L, 3, "고친 글")).thenReturn(PREVIEW);

        givenEngineReturns("REWRITE", new EngineScriptRewrite("고친 글", List.of(), List.of(), null, null));
        assertThat(service.rewrite(7L, 3, ScriptRewriteMode.REWRITE)).isEqualTo(ScriptRewriteResponse.of(PREVIEW, false, false));

        givenEngineReturns("TONE", new EngineScriptRewrite("고친 글", List.of(), List.of(), null, List.of()));
        assertThat(service.rewrite(7L, 3, ScriptRewriteMode.TONE)).isEqualTo(ScriptRewriteResponse.of(PREVIEW, false, false));
    }

    @Test
    void 뜻_바뀜_오류는_C7_문구와_503() {
        assertThat(ErrorCode.SCRIPT_REWRITE_CHANGED_MEANING.getStatus()).isEqualTo(HttpStatus.SERVICE_UNAVAILABLE);
        assertThat(ErrorCode.SCRIPT_REWRITE_CHANGED_MEANING.getMessage())
                .isEqualTo("AI 수정안이 숫자의 조건이나 뜻(예: 기준 → 달성, 이상 → 미만)을 바꿔서 쓰지 않았어요. 다시 시도해 주세요.");
    }

    @Test
    void 더_짧게가_85퍼센트보다_길면_글은_주고_거의_안_줄었다고_표시() {
        givenEngineReturns("SHORTER", new EngineScriptRewrite("고친 글", List.of(), List.of(), 0.87, List.of()));
        when(scriptService.previewRewritten(7L, 3, "고친 글")).thenReturn(PREVIEW);

        ScriptRewriteResponse result = service.rewrite(7L, 3, ScriptRewriteMode.SHORTER);

        assertThat(result.barelyShortened()).isTrue();
        assertThat(result.truncated()).isFalse();
    }

    @Test
    void 저장_상한보다_긴_글은_마지막_문장_끝에서_자르고_잘렸다고_표시() {
        String sentence = "가".repeat(99) + "."; // 100자 문장
        String longText = sentence.repeat(ScriptSlide.MAX_TEXT_LENGTH / 100) + "나".repeat(30);
        givenEngineReturns("REWRITE", new EngineScriptRewrite(longText, null, null, null, List.of()));
        String cut = sentence.repeat(ScriptSlide.MAX_TEXT_LENGTH / 100);
        when(scriptService.previewRewritten(7L, 3, cut)).thenReturn(PREVIEW);

        ScriptRewriteResponse result = service.rewrite(7L, 3, ScriptRewriteMode.REWRITE);

        assertThat(result.truncated()).isTrue();
        verify(scriptService).previewRewritten(7L, 3, cut);
    }

    @Test
    void 문장_끝이_없으면_5000자에서_그냥_자름() {
        assertThat(ScriptRewriteService.cutAtSentenceEnd("가".repeat(6000), 5000)).hasSize(5000);
        assertThat(ScriptRewriteService.cutAtSentenceEnd("가나. 다라", 4)).isEqualTo("가나.");
        assertThat(ScriptRewriteService.cutAtSentenceEnd("짧은 글", 5000)).isEqualTo("짧은 글");
    }

    @Test
    void 소수점은_문장_끝으로_안_봄() { // #267 승민 재리뷰: "3.5배"의 "."에서 자르지 않게
        assertThat(ScriptRewriteService.cutAtSentenceEnd("늘었습니다. 3.5배로 커졌", 10)).isEqualTo("늘었습니다.");
    }

    @Test
    void 저장된_글이_5000자를_넘으면_한도를_쓰기_전에_SCRIPT_REWRITE_TOO_LONG() { // 발표자 노트로 만든 처음 글은 안 잘림
        when(scriptService.getSlideText(7L, 3)).thenReturn("가".repeat(ScriptSlide.MAX_TEXT_LENGTH + 1));

        assertError(() -> service.rewrite(7L, 3, ScriptRewriteMode.SHORTER), ErrorCode.SCRIPT_REWRITE_TOO_LONG);
        verify(dailyUsageLimiter, never()).use(any());
    }

    private static final ScriptSlideResponse PREVIEW = new ScriptSlideResponse(3, "제목", null, null, "고친 글", true, 1, null, 0);

    private void givenEngineReturns(String mode, EngineScriptRewrite result) {
        when(scriptService.getSlideText(7L, 3)).thenReturn("지금 글");
        when(dailyUsageLimiter.use(UsageFeature.SCRIPT_REWRITE)).thenReturn(DAY);
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.rewriteScriptSlide("p1", 3, "지금 글", mode)).thenReturn(result);
    }

    private static void assertError(ThrowableAssert.ThrowingCallable call, ErrorCode expected) {
        assertThatThrownBy(call)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(expected);
    }
}
