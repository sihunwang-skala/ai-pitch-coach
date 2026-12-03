package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * 엔진 사전 코칭 후보 요청 (POST /api/projects/{pid}/coaching-plan/suggest, W3 C9 · 엔진 W-E8).
 * 메시지·그 장의 대본·장표 글을 보내고, 판본(revision)은 엔진이 캐시·기록에 쓰라고 같이 보냄
 */
public record EngineCoachingPlanRequest(
        @JsonProperty("message_id") String messageId,
        @JsonProperty("message_text") String messageText,
        @JsonProperty("slide_no") Integer slideNo,
        String revision,
        @JsonProperty("script_text") String scriptText,   // 그 장 대본
        @JsonProperty("source_text") String sourceText    // 그 장 장표 글. 없으면 null (RFP·제안서 근거는 엔진 발표 건에 이미 있음)
) {
}
