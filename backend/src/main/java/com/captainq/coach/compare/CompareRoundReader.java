package com.captainq.coach.compare;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.ReportAssembler;
import com.captainq.coach.compare.dto.CompareView.CompareItemScore;
import com.captainq.coach.compare.dto.CompareView.CompareKeyword;
import com.captainq.coach.compare.dto.CompareView.CompareQa;
import com.captainq.coach.compare.dto.CompareView.CompareRound;
import com.captainq.coach.compare.dto.CompareView.FillerWord;
import tools.jackson.databind.JsonNode;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 회차 비교 v4의 회차 하나 (#221). 발표 숫자는 엔진 report.json, 질의응답 숫자는 저장해 둔 Q&A 리포트에서 꺼낸다.
 * 칸이 없으면 null (옛 리포트, 메시지 없이 분석 등). 리포트 칸 설명은 ai/analysis-engine/docs/report_json_형식_1.0.md,
 * Q&A 리포트는 ai/qa-lab/docs/QA_REPORT_API.md
 */
final class CompareRoundReader {

    private static final double IN_RANGE_SCORE = 5.0; // 지표 점수 5점 = 기준 안 (ReportAssembler·ReportDigestReader와 같음)
    private static final String FILLER_METRIC = "filler_per_min";
    private static final int FILLER_WORD_LIMIT = 5;
    private static final String NOT_ASKED = "시간이 없어 묻지 못함"; // 답하지 못한 질문 중 묻지도 않은 것 (답변 수에 없음)

    private CompareRoundReader() {
    }

    // report: 엔진 리포트 (없거나 깨졌으면 빈 노드), qaReport: 그 회차 발표의 마지막 질의응답 리포트 (없으면 null)
    static CompareRound read(Attempt attempt, LocalDateTime date, JsonNode report, JsonNode qaReport) {
        return new CompareRound(attempt.getId(), attempt.getAttemptNo(), date,
                ReportAssembler.toHundred(attempt.getTotalScore()), attempt.getRubricVersion(),
                ReportAssembler.totalItemsIn(report),
                items(report), attempt.getDurationSec(),
                fillerCount(report), fillerInRange(report), fillerWords(report),
                number(report.path("metrics").path("gaze_front_ratio").path("value")),
                keywords(report), qaReport == null ? null : qa(qaReport));
    }

    // items.{key} = {label, score, score_100}. 순서는 발표 리포트와 같게 (jsonb가 키 순서를 바꿔서)
    private static List<CompareItemScore> items(JsonNode report) {
        List<CompareItemScore> items = new ArrayList<>();
        for (var entry : report.path("items").properties()) {
            JsonNode item = entry.getValue();
            JsonNode score100 = item.path("score_100");
            items.add(new CompareItemScore(entry.getKey(), text(item.path("label")),
                    score100.isNumber() ? Integer.valueOf(score100.asInt())
                            : ReportAssembler.toHundred(number(item.path("score")))));
        }
        items.sort(Comparator.comparingInt(item -> orderOf(item.key())));
        return items;
    }

    private static int orderOf(String key) {
        int index = ReportAssembler.ITEM_ORDER.indexOf(key);
        return index < 0 ? ReportAssembler.ITEM_ORDER.size() : index;
    }

    // metrics.filler_count(숫자 또는 {value}), 없으면 events.fillers 개수 (발표 리포트 군말 카드와 같음)
    private static Integer fillerCount(JsonNode report) {
        JsonNode count = report.path("metrics").path("filler_count");
        Double value = count.isNumber() ? number(count) : number(count.path("value"));
        if (value != null) {
            return (int) Math.round(value);
        }
        JsonNode fillers = report.path("events").path("fillers");
        return fillers.isArray() ? fillers.size() : null;
    }

    private static Boolean fillerInRange(JsonNode report) {
        for (JsonNode item : report.path("items")) {
            for (JsonNode part : item.path("parts")) {
                if (FILLER_METRIC.equals(text(part.path("metric")))) {
                    Double score = number(part.path("score"));
                    return score == null ? null : score >= IN_RANGE_SCORE;
                }
            }
        }
        return null;
    }

    // events.fillers[].word를 세어 많은 것부터 (같으면 먼저 나온 것). 소리로 찾은 것은 "(음·어 소리)" 그대로
    private static List<FillerWord> fillerWords(JsonNode report) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        for (JsonNode filler : report.path("events").path("fillers")) {
            String word = text(filler.path("word"));
            if (word != null && !word.isBlank()) {
                counts.merge(word.strip(), 1, Integer::sum);
            }
        }
        return counts.entrySet().stream()
                .sorted(Map.Entry.<String, Integer>comparingByValue().reversed()) // 정렬이 안정적이라 같은 수는 먼저 나온 순
                .limit(FILLER_WORD_LIMIT)
                .map(entry -> new FillerWord(entry.getKey(), entry.getValue()))
                .toList();
    }

    // messages.checks[] = {text, pass, …}. pass가 true가 아니면 빠뜨린 것 (발표 리포트 '내용 누락'과 같은 규칙)
    private static List<CompareKeyword> keywords(JsonNode report) {
        JsonNode checks = report.path("messages").path("checks");
        if (!checks.isArray() || checks.isEmpty()) {
            return null;
        }
        List<CompareKeyword> keywords = new ArrayList<>();
        for (JsonNode check : checks) {
            String text = text(check.path("text"));
            keywords.add(new CompareKeyword(text == null ? "" : text, check.path("pass").asBoolean(false)));
        }
        return keywords;
    }

    // Q&A 리포트: sets[].items[]{kind, verdict}, unanswered[]{reason}
    // 질문 수는 물은 질문 수(sets[].items 개수). summary.answers는 답이 있는 줄만 세서, 그걸로 나누면
    // 답이 아예 없는 줄('답변 없음' · '받아쓰기 실패')이 분자에만 들어가 답 못한 비율이 커진다 (#222 리뷰)
    static CompareQa qa(JsonNode qaReport) {
        int asked = 0;
        int followups = 0;
        int handled = 0;
        for (JsonNode set : qaReport.path("sets")) {
            for (JsonNode item : set.path("items")) {
                asked++;
                if ("followup".equals(text(item.path("kind")))) {
                    followups++;
                    if ("맞음".equals(text(item.path("verdict")))) {
                        handled++;
                    }
                }
            }
        }
        int unanswered = 0;
        for (JsonNode item : qaReport.path("unanswered")) {
            if (!NOT_ASKED.equals(text(item.path("reason")))) {
                unanswered++;
            }
        }
        return new CompareQa(asked, followups, handled, unanswered);
    }

    private static Double number(JsonNode node) {
        return node.isNumber() ? node.asDouble() : null;
    }

    private static String text(JsonNode node) {
        return node.isString() ? node.asString() : null;
    }
}
