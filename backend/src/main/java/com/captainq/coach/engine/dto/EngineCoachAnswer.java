package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

// 엔진 POST /api/reports/{id}/ask 응답 (analysis/coach_chat.ask, 엔진 #125). dropped_refs·transcript_trimmed·model은 안 씀
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineCoachAnswer(
        boolean answerable,                                         // 리포트로 답할 수 있었나 (false면 "리포트로는 알 수 없어요" 같은 답)
        String answer,
        List<Ref> refs,                                             // 발표자가 한 말 중 근거 (전사문에 그대로 있는 것만)
        @JsonProperty("unverified_numbers") List<String> unverifiedNumbers, // 리포트·전사문·질문에 없는 숫자 → 화면 "확인 필요"
        @JsonProperty("unverified_quotes") List<String> unverifiedQuotes    // 답에 따옴표로 쓴 말 중 전사문·리포트에 없는 것
) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Ref(
            String quote,
            Double t,                                               // 초
            Integer slide,                                          // 그때 장 번호. 모르면 null
            @JsonProperty("slide_in_answer") Boolean slideInAnswer  // 답이 말한 장과 같은가. 장을 둘 이상 말하면 null
    ) {}
}
