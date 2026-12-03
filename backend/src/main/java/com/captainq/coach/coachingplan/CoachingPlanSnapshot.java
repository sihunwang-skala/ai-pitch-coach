package com.captainq.coach.coachingplan;

import com.captainq.coach.attempt.Attempt;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 회차별 사전 코칭 스냅샷 (W3 C9 "촬영·업로드 → 회차").
 * 회차를 만들 때(업로드·실시간 녹화 둘 다 AttemptService.createAttempt) 고른 계획을 고정하고,
 * 분석 요청 때 timeline.coaching_plans로 보냄. 그 뒤 대본·선택을 바꿔도 이 회차는 그때 값을 씀 (재분석 포함)
 */
@Component
@RequiredArgsConstructor
public class CoachingPlanSnapshot {

    private final MessageCoachingPlanRepository planRepository;
    private final AttemptCoachingPlanRepository attemptPlanRepository;
    private final CoachingContextReader contextReader;
    private final CoachingPlanStore store;

    /**
     * 회차를 만드는 트랜잭션 안에서 부름 (엔진을 안 부름). 고른 것이 있는 메시지마다,
     * 고른 판본이 지금도 그대로일 때만 고정 — 고른 뒤 대본·자료를 고쳤거나 메시지를 지웠으면 빼서 옛 판본의 목표로 채점하지 않음
     */
    public void freeze(Long proposalId, Attempt attempt) {
        for (MessageCoachingPlan plan
                : planRepository.findAllByProposalIdAndSelectedKindIsNotNullOrderByMessageIdAsc(proposalId)) {
            boolean current = contextReader.read(proposalId, plan.getMessageId(), plan.getMessageText())
                    .map(context -> context.revision().equals(plan.getRevision()))
                    .orElse(false);
            Optional<CoachingCandidate> chosen = current ? store.selectedCandidate(plan) : Optional.empty();
            chosen.ifPresent(candidate -> attemptPlanRepository.save(AttemptCoachingPlan.frozen(attempt, plan, candidate)));
        }
    }

    // 분석 요청 timeline.coaching_plans (엔진 칸 이름 snake_case). 고정한 것이 없는 회차(옛 회차·미선택)는 []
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
        item.put("kind", plan.getKind().name());
        item.put("instruction", plan.getInstruction());
        item.put("anchor_text", plan.getAnchorText());
        item.put("slide_no", plan.getSlideNo());
        item.put("source_quote", plan.getSourceQuote());
        item.put("script_quote", plan.getScriptQuote());
        return item;
    }
}
