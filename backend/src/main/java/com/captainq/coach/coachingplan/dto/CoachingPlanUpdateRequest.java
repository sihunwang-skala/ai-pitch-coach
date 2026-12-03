package com.captainq.coach.coachingplan.dto;

import com.captainq.coach.coachingplan.CoachingPlanKind;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

// 사전 코칭 선택 저장 (PUT coaching-plan, W3 C9). kind가 null이면 선택 해제
public record CoachingPlanUpdateRequest(
        @NotBlank @Size(max = 64) String revision, // 조회 때 받은 판본 그대로
        CoachingPlanKind kind
) {
}
