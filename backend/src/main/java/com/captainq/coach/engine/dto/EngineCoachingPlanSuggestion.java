package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 엔진 사전 코칭 후보 응답. 후보 kind는 PAUSE·VOLUME·PITCH·SLOWER·GESTURE (글자 그대로 받고, 모르는 값은 CoachingPlanService가 뺌).
 * source_quote는 등록된 원문(RFP·제안서·장표)의 근거 인용, script_quote는 대본에서 그 메시지를 말하는 대사
 */
public record EngineCoachingPlanSuggestion(
        List<Candidate> candidates,
        @JsonProperty("source_quote") String sourceQuote,
        @JsonProperty("script_quote") String scriptQuote
) {
    public record Candidate(String kind, String instruction, @JsonProperty("anchor_text") String anchorText) {}
}
