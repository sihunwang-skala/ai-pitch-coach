package com.captainq.coach.coachingplan.dto;

import com.captainq.coach.coachingplan.CoachingCandidate;

import java.util.List;

/**
 * 문장별 사전 코칭 (GET·PUT /api/proposals/{proposalId}/messages/{messageId}/coaching-plan, W3 C9).
 * 프론트 types/api.ts의 CoachingPlanView와 같은 모양 (#330)
 */
public record CoachingPlanView(
        String revision,                    // 메시지·대본·장표·근거 판본. 저장할 때 그대로 돌려보냄
        Integer slideNo,                    // 그 메시지가 있는 장. 연결된 장이 없으면 null (추측하지 않음)
        String sourceQuote,                 // 그 장의 원문 근거 인용. 없으면 null
        String scriptQuote,                 // 대본에서 그 메시지를 말하는 대사. 없으면 null
        List<CoachingCandidate> candidates, // 추천 행동 후보. 근거가 없으면 []
        CoachingCandidate selected          // 지금 판본에서 고른 후보. 안 골랐으면 null
) {
}
