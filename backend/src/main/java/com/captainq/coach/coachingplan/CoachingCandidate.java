package com.captainq.coach.coachingplan;

// 추천 행동 후보 하나 (C9 {kind, instruction, anchorText}). instruction은 행동 지시, anchorText는 그 행동을 붙일 대사 조각
public record CoachingCandidate(CoachingPlanKind kind, String instruction, String anchorText) {
}
