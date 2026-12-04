package com.captainq.coach.coachingplan;

import com.captainq.coach.coachingplan.dto.CoachingPlanUpdateRequest;
import com.captainq.coach.coachingplan.dto.CoachingPlanView;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineCoachingPlanRequest;
import com.captainq.coach.engine.dto.EngineCoachingPlanSuggestion;
import com.captainq.coach.engine.dto.EngineCoachingPlanSuggestion.Candidate;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.EngineMessageIds;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.test.util.ReflectionTestUtils;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 문장별 사전 코칭 조회·선택 (W3 C9 GET·PUT /api/proposals/{proposalId}/messages/{messageId}/coaching-plan, W-B8)
class CoachingPlanServiceTest {

    private static final String SCRIPT = "서비스 중단일 텐데요. 저희는 무중단 전환 절차를 적용해 업무가 멈추지 않습니다.";
    private static final CoachingContext CONTEXT = new CoachingContext("무중단 전환", 7, SCRIPT, "전환 절차", "r1");

    private final EngineMessageIds engineMessageIds = mock(EngineMessageIds.class);
    private final CoachingContextReader contextReader = mock(CoachingContextReader.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final MessageCoachingPlanRepository planRepository = mock(MessageCoachingPlanRepository.class);
    private final JsonMapper jsonMapper = JsonMapper.builder().build();
    private final CoachingPlanStore store = new CoachingPlanStore(planRepository, proposalRepository, jsonMapper, contextReader);
    private final CoachingPlanService service =
            new CoachingPlanService(engineMessageIds, contextReader, engineClient, proposalRepository, store);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        when(proposalRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(proposal));
        when(proposalRepository.findById(5L)).thenReturn(Optional.of(proposal));
        when(proposalRepository.getReferenceById(5L)).thenReturn(proposal);
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineMessageIds.textOf(5L, "M4")).thenReturn(Optional.of("무중단 전환"));
        when(contextReader.read(5L, "M4", "무중단 전환")).thenReturn(Optional.of(CONTEXT));
        when(planRepository.save(any(MessageCoachingPlan.class))).thenAnswer(invocation -> invocation.getArgument(0));
    }

    @Test
    void 늦은_이전_판본의_후보가_새_선택을_덮지_않음() {
        CoachingContext newer = new CoachingContext("무중단 전환", 7, SCRIPT, "전환 절차", "r2");
        MessageCoachingPlan saved = saved(newer, CoachingPlanKind.PAUSE);
        when(contextReader.read(5L, "M4", "무중단 전환"))
                .thenReturn(Optional.of(CONTEXT), Optional.of(newer));
        engineSuggests(new Candidate("PAUSE", "한 박자 쉬기", "저희는 무중단 전환 절차를"));

        assertThatThrownBy(() -> service.get(5L, "M4"))
                .isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.COACHING_PLAN_STALE);
        assertThat(saved.getRevision()).isEqualTo("r2");
        assertThat(saved.getSelectedKind()).isEqualTo(CoachingPlanKind.PAUSE);
    }

    // ── 조회 ──

    @Test
    void 처음_조회하면_엔진에_후보를_받아_판본과_함께_저장하고_고른_것은_null() {
        engineSuggests(new Candidate("PAUSE", "한 박자 쉬기", "저희는 무중단 전환 절차를"));

        CoachingPlanView view = service.get(5L, "M4");

        assertThat(view.revision()).isEqualTo("r1");
        assertThat(view.slideNo()).isEqualTo(7);
        assertThat(view.sourceQuote()).isEqualTo("무중단 전환 절차 (제안서 4.2)");
        assertThat(view.scriptQuote()).isEqualTo("저희는 무중단 전환 절차를 적용해");
        assertThat(view.candidates()).extracting("kind", "instruction", "anchorText")
                .containsExactly(tuple(CoachingPlanKind.PAUSE, "한 박자 쉬기", "저희는 무중단 전환 절차를"));
        assertThat(view.selected()).isNull();
        verify(engineClient).suggestCoachingPlan("p1",
                new EngineCoachingPlanRequest("M4", "무중단 전환", 7, "r1", SCRIPT, "전환 절차"));
        verify(planRepository).save(any(MessageCoachingPlan.class));
    }

    @Test
    void 대본에서_다시_찾을_수_없는_후보와_모르는_종류는_뺌() { // C9: 이미 등록된 글에서 인용을 다시 찾을 수 있는 후보만
        engineSuggests(new Candidate("PAUSE", "쉬기", "대본에 없는 문장"),
                new Candidate("JUMP", "뛰기", "저희는 무중단 전환"),
                new Candidate("VOLUME", "크게", "업무가  멈추지 않습니다"), // 띄어쓰기만 다름 → 찾음
                new Candidate("VOLUME", "또 크게", "업무가 멈추지 않습니다"), // 같은 종류 둘째 → 뺌 (저장은 종류로 고름)
                new Candidate("PITCH", " ", "저희는"));

        assertThat(service.get(5L, "M4").candidates()).extracting("kind", "instruction")
                .containsExactly(tuple(CoachingPlanKind.VOLUME, "크게"));
    }

    @Test
    void 같은_판본이면_저장해_둔_것을_돌려주고_엔진을_다시_부르지_않음() {
        MessageCoachingPlan saved = saved(CONTEXT, CoachingPlanKind.PAUSE);

        CoachingPlanView view = service.get(5L, "M4");

        assertThat(view.selected()).extracting("kind").isEqualTo(CoachingPlanKind.PAUSE);
        verify(engineClient, never()).suggestCoachingPlan(anyString(), any());
        assertThat(saved.getSelectedKind()).isEqualTo(CoachingPlanKind.PAUSE);
    }

    @Test
    void 이전_규칙의_후보를_한번_갱신하고_선택과_기존_회차를_보존한다() {
        MessageCoachingPlan saved = saved(CONTEXT, CoachingPlanKind.PAUSE);
        ReflectionTestUtils.setField(saved, "candidateVersion", 1);
        AttemptCoachingPlan oldAttempt = AttemptCoachingPlan.frozen(null, saved, store.selectedCandidate(saved).orElseThrow());
        Candidate pause = new Candidate("PAUSE", "두 문장 사이에 쉬세요", "저희는 무중단 전환 절차를");
        Candidate volume = new Candidate("VOLUME", "조금 크게 말하기", "업무가 멈추지 않습니다.");
        when(engineClient.suggestCoachingPlan(eq("p1"), any())).thenReturn(Optional.of(
                new EngineCoachingPlanSuggestion(List.of(pause, volume), "근거", "대사")));

        CoachingPlanView updated = service.get(5L, "M4");
        assertThat(updated.candidates()).extracting("kind").containsExactly(CoachingPlanKind.PAUSE, CoachingPlanKind.VOLUME);
        assertThat(updated.selected().kind()).isEqualTo(CoachingPlanKind.PAUSE);
        assertThat(updated.selected().instruction()).isEqualTo("한 박자 쉬기");
        service.update(5L, "M4", new CoachingPlanUpdateRequest("r1", CoachingPlanKind.VOLUME));
        AttemptCoachingPlan next = AttemptCoachingPlan.frozen(null, saved, store.selectedCandidate(saved).orElseThrow());
        assertThat(next.getAnchorText()).isEqualTo(volume.anchorText());
        assertThat(service.get(5L, "M4").selected().kind()).isEqualTo(CoachingPlanKind.VOLUME);
        verify(engineClient).suggestCoachingPlan(eq("p1"), any());
        assertThat(oldAttempt.getKind()).isEqualTo(CoachingPlanKind.PAUSE);
        assertThat(oldAttempt.getAnchorText()).isEqualTo(pause.anchorText());
    }

    @ParameterizedTest
    @ValueSource(booleans = {true, false})
    void 기존_선택의_대사나_근거가_바뀌면_한번만_조회하고_선택_해제_뒤_새_후보를_받는다(boolean changedAnchor) {
        MessageCoachingPlan saved = saved(CONTEXT, CoachingPlanKind.PAUSE);
        CoachingCandidate original = store.selectedCandidate(saved).orElseThrow();
        Candidate volume = new Candidate("VOLUME", "조금 크게 말하기", "업무가 멈추지 않습니다.");
        ReflectionTestUtils.setField(saved, "candidateVersion", 1);
        Candidate pause = new Candidate("PAUSE", original.instruction(),
                changedAnchor ? "업무가 멈추지 않습니다." : original.anchorText());
        when(engineClient.suggestCoachingPlan(eq("p1"), any())).thenReturn(Optional.of(
                new EngineCoachingPlanSuggestion(List.of(pause, volume), changedAnchor ? "근거" : "새 근거", "대사")));

        assertThat(service.get(5L, "M4").selected()).isEqualTo(original);
        assertThat(service.get(5L, "M4").candidates()).containsExactly(original);
        verify(engineClient).suggestCoachingPlan(eq("p1"), any());

        service.update(5L, "M4", new CoachingPlanUpdateRequest("r1", null));
        assertThat(service.get(5L, "M4").candidates()).extracting("kind")
                .containsExactly(CoachingPlanKind.PAUSE, CoachingPlanKind.VOLUME);
        assertThat(service.get(5L, "M4").selected()).isNull();
        verify(engineClient, times(2)).suggestCoachingPlan(eq("p1"), any());
    }

    @Test
    void 같은_판본이어도_저장된_후보가_비었으면_엔진에_다시_묻고_받은_후보로_바꿈() { // 엔진을 고쳐 배포한 뒤 (제안 #29)
        MessageCoachingPlan saved = savedWithoutCandidates(CONTEXT);
        engineSuggests(new Candidate("PAUSE", "한 박자 쉬기", "저희는 무중단 전환 절차를"));

        CoachingPlanView view = service.get(5L, "M4");

        assertThat(view.candidates()).extracting("kind").containsExactly(CoachingPlanKind.PAUSE);
        assertThat(view.sourceQuote()).isEqualTo("무중단 전환 절차 (제안서 4.2)");
        assertThat(saved.getCandidatesJson()).contains("PAUSE");
        verify(engineClient).suggestCoachingPlan(eq("p1"), any());
        verify(planRepository, never()).save(any()); // 있는 줄을 고침
    }

    @Test
    void 다시_물어도_엔진이_비워서_주면_빈_후보_그대로() {
        MessageCoachingPlan saved = savedWithoutCandidates(CONTEXT);
        engineSuggests();

        assertThat(service.get(5L, "M4").candidates()).isEmpty();
        assertThat(saved.getCandidatesJson()).isEqualTo("[]");
        verify(engineClient).suggestCoachingPlan(eq("p1"), any());
    }

    @Test
    void 다시_물을_때_엔진이_안_되면_저장해_둔_것을_돌려줌() { // 전에 열리던 화면이 엔진 때문에 오류가 되지 않게
        savedWithoutCandidates(CONTEXT);
        when(engineClient.suggestCoachingPlan(eq("p1"), any()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        CoachingPlanView view = service.get(5L, "M4");

        assertThat(view.revision()).isEqualTo("r1");
        assertThat(view.sourceQuote()).isEqualTo("근거");
        assertThat(view.candidates()).isEmpty();
    }

    @Test
    void 다시_물을_때_엔진에_후보_주소가_없으면_저장해_둔_것을_돌려줌() {
        savedWithoutCandidates(CONTEXT);
        when(engineClient.suggestCoachingPlan(eq("p1"), any())).thenReturn(Optional.empty());

        assertThat(service.get(5L, "M4").sourceQuote()).isEqualTo("근거");
    }

    @Test
    void 장을_못_찾아_빈_후보로_저장한_메시지는_다시_묻지_않음() {
        CoachingContext noSlide = new CoachingContext("무중단 전환", null, null, null, "r1");
        when(contextReader.read(5L, "M4", "무중단 전환")).thenReturn(Optional.of(noSlide));
        savedWithoutCandidates(noSlide);

        assertThat(service.get(5L, "M4").candidates()).isEmpty();
        verify(engineClient, never()).suggestCoachingPlan(anyString(), any());
    }

    @Test
    void 판본이_바뀌면_후보를_새로_받고_고른_것을_지움() { // 자료 판본 변경 시 재선택 (W-F6)
        MessageCoachingPlan saved = saved(new CoachingContext("무중단 전환", 7, "예전 대본", null, "r0"),
                CoachingPlanKind.PAUSE);
        engineSuggests(new Candidate("PAUSE", "한 박자 쉬기", "저희는 무중단 전환 절차를"));

        CoachingPlanView view = service.get(5L, "M4");

        assertThat(view.revision()).isEqualTo("r1");
        assertThat(view.selected()).isNull();
        assertThat(saved.getRevision()).isEqualTo("r1");
        assertThat(saved.getSelectedKind()).isNull();
    }

    @Test
    void 장을_못_찾은_메시지는_엔진을_부르지_않고_후보_없음() { // 근거가 없으면 후보는 빈 목록 (C9)
        when(contextReader.read(5L, "M4", "무중단 전환"))
                .thenReturn(Optional.of(new CoachingContext("무중단 전환", null, null, null, "r1")));

        CoachingPlanView view = service.get(5L, "M4");

        assertThat(view.slideNo()).isNull();
        assertThat(view.candidates()).isEmpty();
        assertThat(view.selected()).isNull();
        verify(engineClient, never()).suggestCoachingPlan(anyString(), any());
    }

    @Test
    void 엔진에_후보_주소가_아직_없으면_후보_없이_저장하지_않음() { // W-E8 전 — 엔진이 생기면 다음 조회 때 받음
        when(engineClient.suggestCoachingPlan(eq("p1"), any())).thenReturn(Optional.empty());

        CoachingPlanView view = service.get(5L, "M4");

        assertThat(view.candidates()).isEmpty();
        assertThat(view.revision()).isEqualTo("r1");
        verify(planRepository, never()).save(any());
    }

    @Test
    void 동시에_처음_조회해_저장이_겹치면_먼저_저장된_것을_돌려줌() {
        engineSuggests(new Candidate("PAUSE", "한 박자 쉬기", "저희는 무중단 전환 절차를"));
        MessageCoachingPlan other = MessageCoachingPlan.suggested(proposal, "M4", CONTEXT, "다른 요청", null, "[]");
        when(planRepository.findByProposalIdAndMessageId(5L, "M4"))
                .thenReturn(Optional.empty(), Optional.of(other));
        when(planRepository.save(any(MessageCoachingPlan.class)))
                .thenThrow(new DataIntegrityViolationException("uk_message_coaching_plan"));

        assertThat(service.get(5L, "M4").sourceQuote()).isEqualTo("다른 요청");
    }

    @Test
    void 이_제안의_메시지가_아니면_404() { // 다른 제안의 메시지 ID·지운 메시지·엔진에 연결 전
        when(engineMessageIds.textOf(5L, "M9")).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.get(5L, "M9"))
                .extracting("errorCode").isEqualTo(ErrorCode.COACHING_MESSAGE_NOT_FOUND);
    }

    @Test
    void 엔진에는_있지만_지금_메시지_목록에_없으면_404() {
        when(contextReader.read(5L, "M4", "무중단 전환")).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.get(5L, "M4"))
                .extracting("errorCode").isEqualTo(ErrorCode.COACHING_MESSAGE_NOT_FOUND);
    }

    // ── 선택 저장 ──

    @Test
    void 그_판본이_준_후보를_고르고_다시_저장해도_한_줄() {
        MessageCoachingPlan saved = saved(CONTEXT, null);

        service.update(5L, "M4", new CoachingPlanUpdateRequest("r1", CoachingPlanKind.PAUSE));
        CoachingPlanView view = service.update(5L, "M4", new CoachingPlanUpdateRequest("r1", CoachingPlanKind.PAUSE));

        assertThat(view.selected()).extracting("kind", "anchorText")
                .containsExactly(CoachingPlanKind.PAUSE, "저희는 무중단 전환 절차를");
        assertThat(saved.getSelectedKind()).isEqualTo(CoachingPlanKind.PAUSE);
        verify(planRepository, never()).save(any()); // 있는 줄을 고침 — 목표가 두 개 생기지 않음
    }

    @Test
    void kind가_null이면_선택_해제() {
        MessageCoachingPlan saved = saved(CONTEXT, CoachingPlanKind.PAUSE);

        CoachingPlanView view = service.update(5L, "M4", new CoachingPlanUpdateRequest("r1", null));

        assertThat(view.selected()).isNull();
        assertThat(saved.getSelectedKind()).isNull();
    }

    @Test
    void 그_판본이_주지_않은_종류는_400() {
        saved(CONTEXT, null);

        assertThatThrownBy(() -> service.update(5L, "M4", new CoachingPlanUpdateRequest("r1", CoachingPlanKind.GESTURE)))
                .extracting("errorCode").isEqualTo(ErrorCode.INVALID_INPUT);
    }

    @Test
    void 고를_때_본_판본이_지금과_다르면_409() { // 대본을 고친 뒤 옛 화면에서 저장
        saved(CONTEXT, null);

        assertThatThrownBy(() -> service.update(5L, "M4", new CoachingPlanUpdateRequest("r0", CoachingPlanKind.PAUSE)))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.COACHING_PLAN_STALE);
    }

    @Test
    void 저장된_판본이_지금_자료와_다르면_409() { // 조회 없이 자료만 바뀐 경우 — 저장된 후보는 옛 판본 것
        saved(new CoachingContext("무중단 전환", 7, "예전", null, "r0"), null);
        when(contextReader.read(5L, "M4", "무중단 전환"))
                .thenReturn(Optional.of(new CoachingContext("무중단 전환", 7, SCRIPT, null, "r0x")));

        assertThatThrownBy(() -> service.update(5L, "M4", new CoachingPlanUpdateRequest("r0", CoachingPlanKind.PAUSE)))
                .extracting("errorCode").isEqualTo(ErrorCode.COACHING_PLAN_STALE);
    }

    @Test
    void 조회한_적_없는_메시지를_저장하면_409() {
        when(planRepository.findForUpdate(5L, "M4")).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.update(5L, "M4", new CoachingPlanUpdateRequest("r1", CoachingPlanKind.PAUSE)))
                .extracting("errorCode").isEqualTo(ErrorCode.COACHING_PLAN_STALE);
    }

    @Test
    void 다른_제안의_메시지를_저장하면_404() {
        when(engineMessageIds.textOf(5L, "M9")).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.update(5L, "M9", new CoachingPlanUpdateRequest("r1", CoachingPlanKind.PAUSE)))
                .extracting("errorCode").isEqualTo(ErrorCode.COACHING_MESSAGE_NOT_FOUND);
        verify(planRepository, times(0)).findForUpdate(any(), any());
    }

    private void engineSuggests(Candidate... candidates) {
        when(engineClient.suggestCoachingPlan(eq("p1"), any())).thenReturn(Optional.of(
                new EngineCoachingPlanSuggestion(List.of(candidates), "무중단 전환 절차 (제안서 4.2)",
                        "저희는 무중단 전환 절차를 적용해")));
    }

    // 저장된 줄 — 후보는 PAUSE 하나
    private MessageCoachingPlan saved(CoachingContext context, CoachingPlanKind selected) {
        String candidates = jsonMapper.writeValueAsString(List.of(
                new CoachingCandidate(CoachingPlanKind.PAUSE, "한 박자 쉬기", "저희는 무중단 전환 절차를")));
        MessageCoachingPlan plan = MessageCoachingPlan.suggested(proposal, "M4", context, "근거", "대사", candidates);
        plan.select(selected);
        when(planRepository.findByProposalIdAndMessageId(5L, "M4")).thenReturn(Optional.of(plan));
        when(planRepository.findForUpdate(5L, "M4")).thenReturn(Optional.of(plan));
        return plan;
    }

    // 저장된 줄 — 엔진이 후보를 비워서 준 것 (근거 글은 있음, 연습 다시 말하기 스냅샷에 씀)
    private MessageCoachingPlan savedWithoutCandidates(CoachingContext context) {
        MessageCoachingPlan plan = MessageCoachingPlan.suggested(proposal, "M4", context, "근거", null, "[]");
        when(planRepository.findByProposalIdAndMessageId(5L, "M4")).thenReturn(Optional.of(plan));
        when(planRepository.findForUpdate(5L, "M4")).thenReturn(Optional.of(plan));
        return plan;
    }
}
