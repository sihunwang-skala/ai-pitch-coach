package com.captainq.coach.coach.dto;

import com.captainq.coach.engine.dto.EngineCoachAnswer;

import java.util.List;

/**
 * AI 코치 답 하나 (저장 안 함). 화면: 답 글 + 근거 인용 + "확인 필요" 표시 + [스크립트에 넣기]
 * 엔진 이름(t, slide_in_answer, sentence …)을 화면 이름으로 바꿔 넘김. 목록이 없으면 빈 목록 (null로 오면 화면이 매번 확인해야 해서)
 * 리포트 근거(회차 있음)든 리허설 전(발표 건 자료 근거)이든 같은 모양
 */
public record CoachAnswerResponse(
        boolean answerable,             // false면 근거로 답할 수 없는 질문 (답 글이 그 안내)
        String answer,
        List<Ref> refs,
        List<String> unverifiedNumbers, // 근거·질문에 없는 숫자 — AI가 지어냈을 수 있음
        List<String> unverifiedQuotes,  // 답에 따옴표로 썼는데 근거에 없는 말
        Suggestion suggestion           // 스크립트에 넣을 추천 문장. 없으면 null (백엔드가 지금 스크립트와 맞춰 본 것)
) {

    public record Ref(
            String quote,           // 근거 글 (발표자가 한 말 또는 자료의 글)
            String source,          // TRANSCRIPT(발표 전사문) · SCRIPT · SLIDES · RFP · PROPOSAL · MESSAGE
            Integer page,           // 장 번호(TRANSCRIPT·SCRIPT·SLIDES) 또는 쪽(RFP·PROPOSAL). 모르면 null
            Double startSec,        // 그 말을 한 시각(초) — TRANSCRIPT만. 자료 인용이면 null (누르면 그 시각부터 재생)
            Integer slide,          // 그때 장 번호. 모르면 null
            Boolean slideInAnswer   // 답이 말한 장과 같은가. false면 다른 장의 말, 장을 둘 이상 말했으면 null
    ) {}

    public record Suggestion(
            int slideNo,            // 넣을 장
            String text,            // 넣을 문장
            String after,           // 그 장의 이 문장 바로 뒤에 넣음 (지금 스크립트에 그대로 있는 글). null이면 장 끝
            int seconds             // 이 문장을 말하는 예상 시간 — 스크립트 화면 예상 시간과 같은 식 (공백 뺀 글자 ÷ 5, 올림)
    ) {}

    public static CoachAnswerResponse from(EngineCoachAnswer answer, Suggestion suggestion) {
        List<Ref> refs = answer.refs() == null ? List.of() : answer.refs().stream()
                .map(ref -> new Ref(ref.quote(), ref.source(), ref.page(), ref.t(), ref.slide(), ref.slideInAnswer()))
                .toList();
        return new CoachAnswerResponse(answer.answerable(), answer.answer(), refs,
                answer.unverifiedNumbers() == null ? List.of() : answer.unverifiedNumbers(),
                answer.unverifiedQuotes() == null ? List.of() : answer.unverifiedQuotes(),
                suggestion);
    }
}
