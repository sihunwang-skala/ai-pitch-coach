package com.captainq.coach.coachingplan;

import com.captainq.coach.attempt.Attempt;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.dao.DataAccessException;
import org.springframework.stereotype.Component;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 회차별 사전 코칭 스냅샷 (W3 C9 "촬영·업로드 → 회차").
 * 회차를 만들 때(업로드·실시간 녹화 둘 다 AttemptService.createAttempt) 고른 계획을 고정하고,
 * 분석 요청 때 timeline.coaching_plans로 보냄. 그 뒤 대본·선택을 바꿔도 이 회차는 그때 값을 씀 (재분석 포함)
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class CoachingPlanSnapshot {

    private final MessageCoachingPlanRepository planRepository;
    private final AttemptCoachingPlanRepository attemptPlanRepository;
    private final CoachingContextReader contextReader;
    private final CoachingPlanStore store;

    /**
     * 회차를 만드는 트랜잭션 안에서 부름 (엔진을 안 부름). 사전 코칭을 연 메시지마다, 그 판본이 지금도 그대로일 때만 고정 —
     * 고른 뒤 대본·자료를 고쳤거나 메시지를 지웠으면 빼서 옛 판본의 목표로 채점하지 않음.
     * 고른 행동이 있으면 그 후보를, 없어도 근거(sourceQuote)가 있으면 행동 없이(kind null) 고정 (C9: C6 다시 말하기의 원문 대조용).
     * 사전 코칭은 선택 기능이라 메시지 하나가 깨져도(저장된 후보 JSON 등) 그 메시지만 건너뛰고 회차는 만듦 (#347 인서 님).
     * DB 오류는 트랜잭션이 이미 롤백 전용이라 그대로 던짐
     */
    public void freeze(Long proposalId, Attempt attempt) {
        for (MessageCoachingPlan plan : planRepository.findAllByProposalIdOrderByMessageIdAsc(proposalId)) {
            try {
                freezeOne(proposalId, attempt, plan);
            } catch (DataAccessException e) {
                throw e;
            } catch (RuntimeException e) {
                log.warn("사전 코칭 스냅샷에서 메시지 하나를 건너뜀: proposalId={} messageId={} error={}",
                        proposalId, plan.getMessageId(), e.getClass().getSimpleName());
            }
        }
    }

    private void freezeOne(Long proposalId, Attempt attempt, MessageCoachingPlan plan) {
        boolean current = contextReader.read(proposalId, plan.getMessageId(), plan.getMessageText())
                .map(context -> context.revision().equals(plan.getRevision()))
                .orElse(false);
        if (!current) {
            return;
        }
        CoachingCandidate chosen = plan.getSelectedKind() == null ? null : store.selectedCandidate(plan).orElse(null);
        if (chosen == null && (plan.getSourceQuote() == null || plan.getSourceQuote().isBlank())) {
            return; // 행동도 근거도 없으면 엔진이 쓸 것이 없음
        }
        attemptPlanRepository.save(AttemptCoachingPlan.frozen(attempt, plan, chosen));
    }

    // 분석 요청 timeline.coaching_plans (엔진 칸 이름 snake_case). 고정한 것이 없는 회차(옛 회차)는 [].
    // kind가 null인 줄은 엔진이 리포트 관측(coaching_outcomes)에는 안 넣고 다시 말하기 원문으로만 씀 (#347 은주 님)
    public List<Map<String, Object>> timelinePlans(Long attemptId) {
        return attemptPlanRepository.findAllByAttemptIdOrderByIdAsc(attemptId).stream()
                .map(CoachingPlanSnapshot::timelinePlan)
                .toList();
    }

    private static Map<String, Object> timelinePlan(AttemptCoachingPlan plan) {
        Map<String, Object> item = new LinkedHashMap<>();
        item.put("message_id", plan.getMessageId());
        item.put("message_text", plan.getMessageText());
        item.put("revision", plan.getRevision());
        item.put("kind", plan.getKind() == null ? null : plan.getKind().name()); // 근거만 고정한 메시지는 null
        item.put("instruction", plan.getInstruction());
        item.put("anchor_text", plan.getAnchorText());
        item.put("slide_no", plan.getSlideNo());
        item.put("source_quote", plan.getSourceQuote());
        item.put("script_quote", plan.getScriptQuote());
        return item;
    }
}
