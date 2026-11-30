package com.captainq.coach.coach.dto;

import com.captainq.coach.engine.dto.EngineCoachAnswer;

import java.util.List;

/**
 * AI 코치 답 하나 (저장 안 함). 화면: 답 글 + 근거 인용(누르면 그 시각부터 재생) + "확인 필요" 표시
 * 엔진 이름(t, slide_in_answer …)을 화면 이름으로 바꿔 넘김. 목록이 없으면 빈 목록 (null로 오면 화면이 매번 확인해야 해서)
 */
public record CoachAnswerResponse(
        boolean answerable,             // false면 리포트로 답할 수 없는 질문 (답 글이 그 안내)
        String answer,
        List<Ref> refs,
        List<String> unverifiedNumbers, // 리포트·전사문·질문에 없는 숫자 — AI가 지어냈을 수 있음
        List<String> unverifiedQuotes   // 답에 따옴표로 썼는데 전사문·리포트에 없는 말
) {

    public record Ref(
            String quote,           // 발표자가 실제로 한 말
            Double startSec,        // 그 말을 한 시각(초). 모르면 null
            Integer slide,          // 그때 장 번호. 모르면 null
            Boolean slideInAnswer   // 답이 말한 장과 같은가. false면 다른 장의 말, 장을 둘 이상 말했으면 null
    ) {}

    public static CoachAnswerResponse from(EngineCoachAnswer answer) {
        List<Ref> refs = answer.refs() == null ? List.of() : answer.refs().stream()
                .map(ref -> new Ref(ref.quote(), ref.t(), ref.slide(), ref.slideInAnswer()))
                .toList();
        return new CoachAnswerResponse(answer.answerable(), answer.answer(), refs,
                answer.unverifiedNumbers() == null ? List.of() : answer.unverifiedNumbers(),
                answer.unverifiedQuotes() == null ? List.of() : answer.unverifiedQuotes());
    }
}
