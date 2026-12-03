package com.captainq.coach.engine.dto;

/**
 * 엔진 부분 연습 호출의 확정된 결과: 성공(result) 또는 확정 실패(failReason). 둘 중 하나만 있음.
 * 바쁨(503)·시간 초과·연결 실패는 확정이 아니라서 여기 안 오고 BusinessException으로 던짐
 */
public record EnginePracticeOutcome(EnginePracticeResult result, String failReason) {

    public static final String AUDIO_REJECTED = "AUDIO_REJECTED";     // 엔진 400 (60초 초과·음원 오류)
    public static final String SOURCE_NOT_FOUND = "SOURCE_NOT_FOUND"; // 엔진 404 (리포트·메시지 없음)

    public static EnginePracticeOutcome done(EnginePracticeResult result) {
        return new EnginePracticeOutcome(result, null);
    }

    public static EnginePracticeOutcome failed(String failReason) {
        return new EnginePracticeOutcome(null, failReason);
    }

    public boolean isDone() {
        return result != null;
    }
}
