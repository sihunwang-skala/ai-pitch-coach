package com.captainq.coach.live.dto;

import com.fasterxml.jackson.annotation.JsonAlias;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

import java.util.List;
import java.util.Map;

/**
 * 질의응답 리포트 한 번 (Q&A 서버 리포트 → 화면 이름, 형식 ai/qa-lab/docs/QA_REPORT_API.md, #188).
 * Q&A 이름(snake_case)은 @JsonAlias로 읽고, 화면에는 camelCase로 나감. review_state(다시 출제 기록)는 서버 안에서만 써서 뺌.
 * 채점 전이거나 평가에 실패한 답은 verdict가 null
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record QaReportView(
        int practice,                   // 몇 번째 연습 (기록이 이어지면 녹화가 바뀌어도 이어짐)
        @JsonAlias("practiced_at") String practicedAt,                  // 이 연습이 끝난 시각 (ISO-8601, UTC). #196 전에 저장한 리포트는 null
        @JsonAlias("practice_dates") Map<String, String> practiceDates, // 연습 번호 → 끝난 시각. Q&A 서버가 지금 들고 있는 연습만
        Summary summary,
        List<Evaluator> evaluators,     // 위원별 카드
        List<QuestionSet> sets,         // 질문과 꼬리질문 묶음
        List<Unanswered> unanswered,    // 답하지 못한 질문
        @JsonAlias("coming_back") ComingBack comingBack // 다음 연습에 다시 나오는 질문
) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Summary(
            Map<String, Integer> verdicts,                  // 맞음 · 부분 맞음 · 틀림 · 모름 → 개수
            @JsonAlias("avg_seconds") Double avgSeconds,    // 평균 답변 시간(초)
            Integer answers, Integer first, Integer followups, Integer interjections, Integer graded
    ) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Evaluator(
            String key,                 // business · tech · security · price · people · external
            String name,                // 예 "기술 평가위원"
            String verdict,             // 잘 받아냄 · 흔들림 · 막힘 · 평가하지 못함
            @JsonAlias("looks_at") String looksAt, // 위원이 보는 것 (예 "구조, 개발, 데이터, AI …")
            Integer questions, Integer followups, Integer interjections,
            List<String> good, List<String> improve
    ) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record QuestionSet(
            Integer n,
            String evaluator,           // 위원 key
            String status,              // 충분 · 보통 · 약함 · 답변 없음 · 평가하지 못함
            Integer followups, Integer interjections,
            @JsonAlias("talk_seconds") Double talkSeconds, // 대화 시간: 질문을 읽기 시작해서 마지막 답변이 끝날 때까지(초). 못 쟀으면 null
            List<Item> items
    ) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Item(
            Integer n,
            String ref,                 // 묶음 안 번호: 질문 "3", 꼬리질문·끼어들기 "3-1"
            String kind,                // question · followup · interjection
            String label,
            String question,
            String answer,              // 발표자가 답한 말 (받아쓰기)
            String verdict,             // 맞음 · 부분 맞음 · 틀림 · 모름 (채점 전·실패면 null)
            List<String> tags,
            Double seconds,
            String good,
            String improve,
            @JsonAlias("better_answer") String betterAnswer,    // 자료에서 만든 예시 답. 빈 글이면 못 만듦
            @JsonAlias("needs_check") Boolean needsCheck,
            List<Evidence> evidence,
            String lens,
            Boolean mine,               // 내가 추가한 질문
            Boolean review,             // 다시 나온 질문
            @JsonAlias("interrupt_kind") String interruptKind
    ) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Evidence(String source, String quote) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Unanswered(
            String question,
            String kind,
            String reason,              // 답 못함(모름) · 답변 없음 · 받아쓰기 실패 · 시간이 없어 묻지 못함
            String ref,                 // items의 ref와 같은 번호. 시간이 없어 묻지 못한 질문은 null
            String evaluator            // 위원 key
    ) {}

    // next: 다음 연습에 나옴 · later: 맞혀서 몇 회차 뒤 한 번 더 · done: 두 번 맞혀 끝 (화면은 next만 보여도 됨)
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record ComingBack(List<Coming> next, List<Coming> later, List<Coming> done) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Coming(
            String question,
            String reason,
            @JsonAlias("from_practice") Integer fromPractice,
            Integer correct,            // 맞힌 횟수
            Integer need                // 끝나려면 맞혀야 하는 횟수
    ) {}
}
