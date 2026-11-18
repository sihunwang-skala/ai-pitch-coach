package com.captainq.coach.attempt.dto;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptFailReason;
import com.captainq.coach.attempt.AttemptStatus;

// 회차 상태 — 회차 만들기·분석 시작·상태 확인이 모두 이 모양으로 응답 (프론트 AttemptStatusResponse)
public record AttemptStatusResponse(
        Long attemptId,
        int attemptNo,
        AttemptStatus status,
        AttemptFailReason failReason  // FAILED일 때만, 아니면 null
) {
    public static AttemptStatusResponse from(Attempt attempt) {
        return new AttemptStatusResponse(attempt.getId(), attempt.getAttemptNo(), attempt.getStatus(),
                attempt.getFailReason());
    }
}
