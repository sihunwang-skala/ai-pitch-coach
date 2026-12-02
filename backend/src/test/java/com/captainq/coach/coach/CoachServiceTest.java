package com.captainq.coach.coach;

import com.captainq.coach.attempt.AttemptService;
import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.coach.dto.CoachAnswerResponse;
import com.captainq.coach.engine.dto.EngineCoachAnswer;
import com.captainq.coach.engine.dto.EngineCoachOpener;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.ScriptAssembler;
import com.captainq.coach.script.ScriptService;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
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
    private final EngineProjectLinker engineProjectLinker = mock(EngineProjectLinker.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final ScriptService scriptService = mock(ScriptService.class); // 기본: 지금 스크립트 없음(빈 Optional)
    private final CoachService service = new CoachService(attemptService, engineClient, dailyUsageLimiter,
            engineProjectLinker, proposalRepository, scriptService, new ScriptAssembler());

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

    // ── 발표 건 자료 근거 (리허설 전, 엔진 #189) ──

    @Test
    void 회차가_없으면_발표_건_자료를_맞춘_뒤_리허설_전_코치에_물음() {
        when(proposalRepository.existsById(7L)).thenReturn(true);
        when(dailyUsageLimiter.use(UsageFeature.COACH)).thenReturn(DAY);
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.askProjectCoach("p1", "3장에 뭘 더 말할까요?")).thenReturn(answer(null));

        CoachAnswerResponse response = service.ask(7L, null, " 3장에 뭘 더 말할까요? ");

        assertThat(response.answer()).isEqualTo("답");
        verify(engineClient, never()).askCoach(anyString(), anyString());
    }

    @Test
    void 회차_리포트_질문도_묻기_전에_발표_건_자료를_맞춤() { // 엔진이 리포트 질문에도 발표 건 자료를 같이 넣음 (은주 님 12/1)
        when(attemptService.getReportEngineId(7L, 3L)).thenReturn("r1");
        when(dailyUsageLimiter.use(UsageFeature.COACH)).thenReturn(DAY);
        when(engineClient.askCoach("r1", "속도는 어땠어?")).thenReturn(answer(null));

        service.ask(7L, 3L, "속도는 어땠어?");

        verify(engineProjectLinker).ensureProject(7L);
        verify(engineClient, never()).askProjectCoach(anyString(), anyString());
    }

    @Test
    void 없는_제안이면_한도에서_세지_않음() {
        when(proposalRepository.existsById(7L)).thenReturn(false);

        assertError(() -> service.ask(7L, null, "질문"), ErrorCode.PROPOSAL_NOT_FOUND);
        verify(dailyUsageLimiter, never()).use(any());
    }

    @Test
    void 발표_건을_맞추다_엔진이_안되면_잡아_둔_한_번을_돌려줌() {
        when(proposalRepository.existsById(7L)).thenReturn(true);
        when(dailyUsageLimiter.use(UsageFeature.COACH)).thenReturn(DAY);
        when(engineProjectLinker.ensureProject(7L)).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertError(() -> service.ask(7L, null, "질문"), ErrorCode.ENGINE_UNAVAILABLE);
        verify(dailyUsageLimiter).refundIfNotRunning(eq(UsageFeature.COACH), eq(DAY), any());
    }

    // ── 추천 문장 확인 (지금 스크립트와 맞춰 봄) ──

    @Test
    void 추천_문장은_장과_after가_지금_스크립트에_있으면_그대로_예상_초를_붙임() {
        when(scriptService.findCurrentSlideTexts(7L))
                .thenReturn(Optional.of(Map.of(3, "보안을 중시합니다. 다음은 일정입니다.")));

        CoachAnswerResponse.Suggestion suggestion = service.checkSuggestion(7L,
                new EngineCoachAnswer.Suggestion(3, " ISMS-P 인증을 보유하고 있습니다. ", "보안을 중시합니다."));

        // 공백 뺀 18자 ÷ 5 → 올림 4초 (스크립트 화면 예상 시간과 같은 식)
        assertThat(suggestion).isEqualTo(new CoachAnswerResponse.Suggestion(
                3, "ISMS-P 인증을 보유하고 있습니다.", "보안을 중시합니다.", 4));
    }

    @Test
    void after가_지금_스크립트에_없으면_null이라_장_끝에_넣음() { // 그 사이 사용자가 고쳤거나 엔진이 바꿔 적음
        when(scriptService.findCurrentSlideTexts(7L)).thenReturn(Optional.of(Map.of(3, "보안을 가장 중시합니다.")));

        assertThat(service.checkSuggestion(7L, new EngineCoachAnswer.Suggestion(3, "인증을 보유합니다.", "보안을 중시합니다.")))
                .extracting("slideNo", "after").containsExactly(3, null);
    }

    @Test
    void 지금_스크립트에_없는_장이면_추천을_빼고_답은_그대로() {
        when(scriptService.findCurrentSlideTexts(7L)).thenReturn(Optional.of(Map.of(1, "안녕하십니까.")));

        assertThat(service.checkSuggestion(7L, new EngineCoachAnswer.Suggestion(9, "인증을 보유합니다.", null))).isNull();
    }

    @Test
    void 맞춰_볼_스크립트가_없으면_장은_엔진을_믿고_after만_null() { // 스크립트 화면을 아직 안 열었음
        assertThat(service.checkSuggestion(7L, new EngineCoachAnswer.Suggestion(3, "인증을 보유합니다.", "보안을 중시합니다.")))
                .extracting("slideNo", "after").containsExactly(3, null);
    }

    // ── 첫 말 ──

    @Test
    void 분석한_적_없는_제안이면_첫_말_없이_엔진에_묻지_않음() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getEngineProjectId()).thenReturn(null);

        assertThat(service.opener(7L, null)).isEmpty();
        verify(engineClient, never()).fetchCoachOpener(anyString(), any());
    }

    @Test
    void 리포트_화면에서_열면_그_회차까지로_첫_말을_받음() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(attemptService.getReportEngineId(7L, 3L)).thenReturn("r1");
        when(engineClient.fetchCoachOpener("p1", "r1"))
                .thenReturn(Optional.of(new EngineCoachOpener("지난 회차에 '보안 인증' 메시지를 빠뜨렸어요", "보안 인증", 1)));

        assertThat(service.opener(7L, 3L)).get().extracting("messageText").isEqualTo("보안 인증");
        verify(dailyUsageLimiter, never()).use(any()); // LLM 없음 → 한도 안 셈
    }

    @Test
    void 분석_중이거나_실패한_회차로_열면_첫_말_없이_204() { // 첫 말은 없어도 되는 기능 (#192 인서 님 2)
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(attemptService.getReportEngineId(7L, 3L)).thenThrow(new BusinessException(ErrorCode.REPORT_NOT_READY));
        when(attemptService.getReportEngineId(7L, 4L)).thenThrow(new BusinessException(ErrorCode.ATTEMPT_ANALYSIS_FAILED));

        assertThat(service.opener(7L, 3L)).isEmpty();
        assertThat(service.opener(7L, 4L)).isEmpty();
        verify(engineClient, never()).fetchCoachOpener(anyString(), any());
    }

    private EngineCoachAnswer answer(EngineCoachAnswer.Suggestion suggestion) {
        return new EngineCoachAnswer(true, "답", List.of(), List.of(), List.of(), suggestion);
    }

    private void assertError(Runnable call, ErrorCode expected) {
        assertThatThrownBy(call::run)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode")
                .isEqualTo(expected);
    }
}
