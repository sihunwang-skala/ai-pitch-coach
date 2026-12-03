package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * 엔진 부분 연습 요청 (POST /api/reports/{sid}/practice, W3 C6 · 엔진 W-E3).
 * 같은 practice_id·idempotency_key로 다시 보내면 엔진이 저장된 결과를 돌려줌 (응답 유실·임대 만료 뒤 재접수)
 */
public record EnginePracticeRequest(
        @JsonProperty("audio_url") String audioUrl,       // 300초짜리 받기 주소. 로그에 안 남김
        @JsonProperty("message_id") String messageId,
        String line,
        @JsonProperty("practice_id") String practiceId,
        @JsonProperty("idempotency_key") String idempotencyKey
) {
}
