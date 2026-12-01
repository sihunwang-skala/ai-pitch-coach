package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

// 엔진 GET /api/projects/{pid}에서 Q&A 시작에 쓰는 칸만: 엔진 발표 건에 넣어 둔 RFP·제안서 글 (없으면 null)
public record EngineProjectTexts(
        @JsonProperty("rfp_text") String rfpText,
        @JsonProperty("proposal_text") String proposalText
) {
}
