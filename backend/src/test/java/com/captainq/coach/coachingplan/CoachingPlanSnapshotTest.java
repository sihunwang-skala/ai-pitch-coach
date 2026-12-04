package com.captainq.coach.coachingplan;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.dao.QueryTimeoutException;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

// 회차를 만들 때 고른 사전 코칭을 고정하고(C9 회차 스냅샷), 분석 요청 timeline.coaching_plans로 보냄
class CoachingPlanSnapshotTest {

    private static final CoachingContext CONTEXT = new CoachingContext("무중단 전환", 7, "대본", "장표", "r1");
    private static final CoachingCandidate PAUSE =
            new CoachingCandidate(CoachingPlanKind.PAUSE, "한 박자 쉬기", "저희는 무중단 전환 절차를");

    private final MessageCoachingPlanRepository planRepository = mock(MessageCoachingPlanRepository.class);
    private final AttemptCoachingPlanRepository attemptPlanRepository = mock(AttemptCoachingPlanRepository.class);
    private final CoachingContextReader contextReader = mock(CoachingContextReader.class);
    private final JsonMapper jsonMapper = JsonMapper.builder().build();
    private final CoachingPlanStore store =
            new CoachingPlanStore(planRepository, mock(ProposalRepository.class), jsonMapper, mock(CoachingContextReader.class));
    private final CoachingPlanSnapshot snapshot =
            new CoachingPlanSnapshot(planRepository, attemptPlanRepository, contextReader, store);

    private final Proposal proposal = mock(Proposal.class);
    private final Attempt attempt = Attempt.uploaded(proposal, 2);

    @Test
    void 고른_것이_있고_판본이_그대로면_그_후보를_회차에_고정() {
        selected("M4", CONTEXT);
        when(contextReader.read(5L, "M4", "무중단 전환")).thenReturn(Optional.of(CONTEXT));

        snapshot.freeze(5L, attempt);

        ArgumentCaptor<AttemptCoachingPlan> frozen = ArgumentCaptor.forClass(AttemptCoachingPlan.class);
        verify(attemptPlanRepository).save(frozen.capture());
        AttemptCoachingPlan plan = frozen.getValue();
        assertThat(plan.getAttempt()).isSameAs(attempt);
        assertThat(plan.getMessageId()).isEqualTo("M4");
        assertThat(plan.getMessageText()).isEqualTo("무중단 전환");
        assertThat(plan.getRevision()).isEqualTo("r1");
        assertThat(plan.getKind()).isEqualTo(CoachingPlanKind.PAUSE);
        assertThat(plan.getInstruction()).isEqualTo("한 박자 쉬기");
        assertThat(plan.getAnchorText()).isEqualTo("저희는 무중단 전환 절차를");
        assertThat(plan.getSlideNo()).isEqualTo(7);
        assertThat(plan.getSourceQuote()).isEqualTo("근거");
        assertThat(plan.getScriptQuote()).isEqualTo("대사");
    }

    @Test
    void 고른_뒤_대본이_바뀌었으면_고정하지_않음() { // 다시 고르라고 했으니 옛 판본의 목표로 채점하지 않음
        selected("M4", CONTEXT);
        when(contextReader.read(5L, "M4", "무중단 전환"))
                .thenReturn(Optional.of(new CoachingContext("무중단 전환", 7, "고친 대본", "장표", "r2")));

        snapshot.freeze(5L, attempt);

        verify(attemptPlanRepository, never()).save(any());
    }

    @Test
    void 고른_메시지를_지웠으면_고정하지_않음() {
        selected("M4", CONTEXT);
        when(contextReader.read(5L, "M4", "무중단 전환")).thenReturn(Optional.empty());

        snapshot.freeze(5L, attempt);

        verify(attemptPlanRepository, never()).save(any());
    }

    @Test
    void 고르지_않았어도_근거가_있으면_행동_없이_고정() { // #347 은주 님 — C6 다시 말하기가 원문 대조에 씀
        MessageCoachingPlan plan = MessageCoachingPlan.suggested(proposal, "M4", CONTEXT, "근거", "대사",
                jsonMapper.writeValueAsString(List.of(PAUSE)));
        when(planRepository.findAllByProposalIdOrderByMessageIdAsc(5L)).thenReturn(List.of(plan));
        when(contextReader.read(5L, "M4", "무중단 전환")).thenReturn(Optional.of(CONTEXT));

        snapshot.freeze(5L, attempt);

        ArgumentCaptor<AttemptCoachingPlan> frozen = ArgumentCaptor.forClass(AttemptCoachingPlan.class);
        verify(attemptPlanRepository).save(frozen.capture());
        assertThat(frozen.getValue().getKind()).isNull();
        assertThat(frozen.getValue().getInstruction()).isNull();
        assertThat(frozen.getValue().getAnchorText()).isNull();
        assertThat(frozen.getValue().getSourceQuote()).isEqualTo("근거");
        assertThat(frozen.getValue().getRevision()).isEqualTo("r1");
    }

    @Test
    void 행동도_근거도_없으면_고정하지_않음() {
        MessageCoachingPlan plan = MessageCoachingPlan.suggested(proposal, "M4", CONTEXT, null, "대사", "[]");
        when(planRepository.findAllByProposalIdOrderByMessageIdAsc(5L)).thenReturn(List.of(plan));
        when(contextReader.read(5L, "M4", "무중단 전환")).thenReturn(Optional.of(CONTEXT));

        snapshot.freeze(5L, attempt);

        verify(attemptPlanRepository, never()).save(any());
    }

    @Test
    void 저장된_후보가_깨진_메시지는_건너뛰고_나머지는_고정하고_회차는_만듦() { // #347 인서 님
        MessageCoachingPlan broken = MessageCoachingPlan.suggested(proposal, "M1", CONTEXT, "근거", "대사", "깨진 JSON");
        broken.select(CoachingPlanKind.PAUSE);
        MessageCoachingPlan fine = MessageCoachingPlan.suggested(proposal, "M4", CONTEXT, "근거", "대사",
                jsonMapper.writeValueAsString(List.of(PAUSE)));
        fine.select(CoachingPlanKind.PAUSE);
        when(planRepository.findAllByProposalIdOrderByMessageIdAsc(5L)).thenReturn(List.of(broken, fine));
        when(contextReader.read(eq(5L), any(), eq("무중단 전환"))).thenReturn(Optional.of(CONTEXT));

        snapshot.freeze(5L, attempt);

        ArgumentCaptor<AttemptCoachingPlan> frozen = ArgumentCaptor.forClass(AttemptCoachingPlan.class);
        verify(attemptPlanRepository).save(frozen.capture());
        assertThat(frozen.getValue().getMessageId()).isEqualTo("M4");
    }

    @Test
    void DB_오류는_삼키지_않고_던짐() { // 트랜잭션이 이미 롤백 전용이라 숨기면 커밋 때 알 수 없는 오류가 됨
        selected("M4", CONTEXT);
        when(contextReader.read(5L, "M4", "무중단 전환")).thenThrow(new QueryTimeoutException("timeout"));

        assertThatThrownBy(() -> snapshot.freeze(5L, attempt)).isInstanceOf(QueryTimeoutException.class);
    }

    @Test
    void 고른_것이_없으면_아무것도_고정하지_않음() { // 사전 코칭을 연 메시지가 없음 → 옛 회차처럼 coaching_plans []
        when(planRepository.findAllByProposalIdOrderByMessageIdAsc(5L)).thenReturn(List.of());

        snapshot.freeze(5L, attempt);

        verify(attemptPlanRepository, never()).save(any());
        verifyNoInteractions(contextReader);
    }

    @Test
    void timeline에는_회차에_고정한_값을_snake_case로() {
        MessageCoachingPlan plan = selected("M4", CONTEXT);
        when(attemptPlanRepository.findAllByAttemptIdOrderByIdAsc(3L))
                .thenReturn(List.of(AttemptCoachingPlan.frozen(attempt, plan, PAUSE)));

        List<Map<String, Object>> plans = snapshot.timelinePlans(3L);

        assertThat(plans).singleElement().satisfies(each -> assertThat(each)
                .containsEntry("message_id", "M4")
                .containsEntry("message_text", "무중단 전환")
                .containsEntry("revision", "r1")
                .containsEntry("kind", "PAUSE")
                .containsEntry("instruction", "한 박자 쉬기")
                .containsEntry("anchor_text", "저희는 무중단 전환 절차를")
                .containsEntry("slide_no", 7)
                .containsEntry("source_quote", "근거")
                .containsEntry("script_quote", "대사"));
    }

    @Test
    void timeline에서_근거만_고정한_메시지는_kind가_null() {
        MessageCoachingPlan plan = MessageCoachingPlan.suggested(proposal, "M4", CONTEXT, "근거", "대사", "[]");
        when(attemptPlanRepository.findAllByAttemptIdOrderByIdAsc(3L))
                .thenReturn(List.of(AttemptCoachingPlan.frozen(attempt, plan, null)));

        assertThat(snapshot.timelinePlans(3L)).singleElement().satisfies(each -> assertThat(each)
                .containsEntry("message_id", "M4")
                .containsEntry("kind", null)
                .containsEntry("instruction", null)
                .containsEntry("anchor_text", null)
                .containsEntry("source_quote", "근거"));
    }

    @Test
    void timeline은_회차에_고정한_값만_읽어서_나중에_선택을_바꿔도_그대로() { // 대본 수정 뒤 기존 회차 보존
        when(attemptPlanRepository.findAllByAttemptIdOrderByIdAsc(3L)).thenReturn(List.of());

        assertThat(snapshot.timelinePlans(3L)).isEmpty(); // 옛 회차·미선택 회차
        verifyNoInteractions(planRepository, contextReader);
    }

    private MessageCoachingPlan selected(String messageId, CoachingContext context) {
        MessageCoachingPlan plan = MessageCoachingPlan.suggested(proposal, messageId, context, "근거", "대사",
                jsonMapper.writeValueAsString(List.of(PAUSE)));
        plan.select(CoachingPlanKind.PAUSE);
        when(planRepository.findAllByProposalIdOrderByMessageIdAsc(5L)).thenReturn(List.of(plan));
        return plan;
    }
}
