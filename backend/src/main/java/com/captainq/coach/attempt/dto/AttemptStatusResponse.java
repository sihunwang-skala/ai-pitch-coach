package com.captainq.coach.attempt.dto;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptFailReason;
import com.captainq.coach.attempt.AttemptStatus;

// 회차 상태 — 회차 만들기·분석 시작·상태 확인이 모두 이 모양으로 응답 (프론트 AttemptStatusResponse)
public record AttemptStatusResponse(
        Long attemptId,
        int attemptNo,
        AttemptStatus status,
        AttemptFailReason failReason, // FAILED일 때만, 아니면 null
        // 분석 단계 (분석 중 모달용): 상태 확인이 엔진에 물었고 엔진이 아직 분석 중일 때만 값이 있음.
        // QUEUED / TRANSCRIBING / MEASURING / REPORTING — 엔진 값을 글자 그대로 넘김(단계가 늘어도 서버가 안 깨지게).
        // 엔진에 물을 때마다 새로 받는 값이라 DB에 저장하지 않음
        String stage
) {
    // 단계 없이 (회차 만들기·분석 시작·분석 중이 아닐 때·엔진이 잠깐 안 닿을 때)
    public static AttemptStatusResponse from(Attempt attempt) {
        return of(attempt, null);
    }

    public static AttemptStatusResponse of(Attempt attempt, String stage) {
        return new AttemptStatusResponse(attempt.getId(), attempt.getAttemptNo(), attempt.getStatus(),
                attempt.getFailReason(), stage);
    }
}
