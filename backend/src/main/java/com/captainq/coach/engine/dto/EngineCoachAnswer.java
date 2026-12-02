package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 엔진 AI 코치 응답 (analysis/coach_chat). 두 주소가 같은 모양:
 * POST /api/reports/{id}/ask (리포트 근거, 엔진 #125) · POST /api/projects/{id}/ask (리허설 전, 발표 건 자료 근거, 엔진 #189)
 * dropped_refs·transcript_trimmed·message_streaks·materials_trimmed·model은 안 씀
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineCoachAnswer(
        boolean answerable,                                         // 근거로 답할 수 있었나 (false면 "알 수 없어요" 같은 답)
        String answer,
        List<Ref> refs,                                             // 근거 인용 (전사문·자료에 그대로 있는 것만)
        @JsonProperty("unverified_numbers") List<String> unverifiedNumbers, // 근거·질문에 없는 숫자 → 화면 "확인 필요"
        @JsonProperty("unverified_quotes") List<String> unverifiedQuotes,   // 답에 따옴표로 쓴 말 중 근거에 없는 것
        Suggestion suggestion                                       // 스크립트에 넣을 추천 문장. 없으면 null
) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Ref(
            String quote,
            String source,                                          // TRANSCRIPT · SCRIPT · SLIDES · RFP · PROPOSAL · MESSAGE
            Integer page,                                           // 장 번호(TRANSCRIPT·SCRIPT·SLIDES) 또는 쪽(RFP·PROPOSAL). 모르면 null
            Double t,                                               // 초 (TRANSCRIPT만, 자료 인용이면 null)
            Integer slide,                                          // 그때 장 번호. 모르면 null
            @JsonProperty("slide_in_answer") Boolean slideInAnswer  // 답이 말한 장과 같은가. 장을 둘 이상 말하면 null
    ) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Suggestion(
            Integer slide,      // 넣을 장
            String sentence,    // 넣을 문장
            String after        // 그 장 스크립트의 어느 문장 뒤에 (원문 그대로). 못 맞췄으면 null = 장 끝
    ) {}
}
