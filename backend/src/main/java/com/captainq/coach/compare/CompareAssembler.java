package com.captainq.coach.compare;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.ReportAssembler;
import com.captainq.coach.compare.dto.CompareView;
import com.captainq.coach.compare.dto.CompareView.CompareAttempt;
import com.captainq.coach.compare.dto.CompareView.CompareMetric;
import com.captainq.coach.compare.dto.CompareView.CompareRound;
import com.captainq.coach.compare.dto.CompareView.CompareTargets;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.function.Function;

/**
 * 회차 비교 계산 규칙 — 회차 목록을 화면이 그릴 수 있는 모양으로 바꾼다.
 * 지표 값은 엔진 report.json(Attempt.reportJson)에서 꺼낸다. 칸 설명은 ai/analysis-engine/docs/report_json_형식_1.0.md
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class CompareAssembler {

    private static final String NO_VALUE = "-"; // 그 회차 리포트에 값이 없을 때 표에 넣는 글자

    // v4 화면의 목표 값 (피그마 '리포트 · 회차 비교'의 값). 엔진 기준표에는 "만점" 기준만 있어서 화면 목표는 여기서 정함
    // 바꾸면 화면 문구("목표 60% 이상" 등)도 같이 바뀜
    static final double TARGET_GAZE_RATIO = 0.6;
    static final double TARGET_FOLLOWUP_HANDLED_RATIO = 0.7;
    static final double TARGET_UNANSWERED_RATIO = 0.1;

    private final JsonMapper jsonMapper; // Spring이 만들어 둔 JSON 변환기를 받아 씀 (설정을 한 곳에서 관리)

    // 질의응답·발표 시간 없이 (예전 화면 칸만 보는 시험용)
    public CompareView assemble(List<Attempt> attempts) {
        return assemble(attempts, Map.of(), null);
    }

    /**
     * @param attempts            분석이 끝난(DONE) 회차만, 회차 번호 오름차순
     * @param qaReports           회차 id → 그 회차 발표로 한 질의응답의 마지막 리포트 원본 JSON (없는 회차는 빠짐)
     * @param presentationMinutes 제안의 발표 시간(분). 안 정했으면 null
     */
    public CompareView assemble(List<Attempt> attempts, Map<Long, String> qaReports, Integer presentationMinutes) {
        CompareTargets targets = new CompareTargets(presentationMinutes, TARGET_GAZE_RATIO,
                TARGET_FOLLOWUP_HANDLED_RATIO, TARGET_UNANSWERED_RATIO);
        if (attempts.isEmpty()) {
            return new CompareView(List.of(), List.of(), List.of(), List.of(), targets);
        }
        List<JsonNode> reports = attempts.stream().map(this::parseReport).toList();

        List<CompareAttempt> compareAttempts = attempts.stream()
                .map(attempt -> new CompareAttempt(
                        attempt.getId(), attempt.getAttemptNo(), rehearsedDate(attempt), hundred(attempt)))
                .toList();

        List<Double> speeds = numbers(reports, report -> metricValue(report, "spm"), 0);
        List<Double> speedScores = numbers(reports, this::speedScore, 1);
        List<Double> gazes = numbers(reports, report -> percent(metricValue(report, "gaze_front_ratio")), 0);
        List<Double> fillers = numbers(reports, report -> metricValue(report, "filler_count"), 0);
        List<Double> omissions = numbers(reports, this::omissionCount, 0);
        // 발표 점수는 100점 (발표 리포트·내 제안 카드와 같은 ReportAssembler.toHundred)
        List<Double> scores = attempts.stream().map(this::hundred).toList();
        String firstVersion = attempts.getFirst().getRubricVersion();
        boolean sameVersion = firstVersion != null && firstVersion.equals(attempts.getLast().getRubricVersion());
        List<String> firstTotalItems = ReportAssembler.totalItemsIn(reports.getFirst());
        boolean scoresComparable = sameVersion && !firstTotalItems.isEmpty()
                && firstTotalItems.equals(ReportAssembler.totalItemsIn(reports.getLast()));

        List<CompareMetric> metrics = List.of(
                // 말 속도는 빠를수록/느릴수록 좋은 게 아니라서, 엔진이 매긴 속도 점수가 올랐는지로 판단
                metric("SPEED", "말 속도", speeds, 0, "", "", sameVersion ? decideLevel(speedScores, true) : null),
                metric("GAZE", "시선 유지율", gazes, 0, "%", "%p", decideLevel(gazes, true)),
                metric("FILLER", "군말", fillers, 0, "회", "", decideLevel(fillers, false)),
                metric("OMISSION", "내용 누락", omissions, 0, "곳", "", decideLevel(omissions, false)),
                metric("SCORE", "발표 점수", scores, 0, "점", "점",
                        scoresComparable ? decideLevel(scores, true) : null, scoresComparable));

        List<CompareRound> rounds = new ArrayList<>();
        for (int i = 0; i < attempts.size(); i++) {
            Attempt attempt = attempts.get(i);
            // 저장 전 회차는 id가 null (Map.of는 null 키를 찾으면 예외)
            String qaJson = attempt.getId() == null ? null : qaReports.get(attempt.getId());
            rounds.add(CompareRoundReader.read(attempt, rehearsedDate(attempt), reports.get(i),
                    parseQaReport(attempt.getId(), qaJson)));
        }
        return new CompareView(compareAttempts, metrics, coachingPoints(reports.getLast()), rounds, targets);
    }

    // 발표 점수 100점. 점수가 없는 회차면 null
    private Double hundred(Attempt attempt) {
        Integer score = ReportAssembler.toHundred(attempt.getTotalScore());
        return score == null ? null : score.doubleValue();
    }

    // 회차 날짜 = 실제로 연습한 시각. createdAt은 우리 DB에 저장된 시각이라 엔진에서 가져온 회차는 연습한 날과 다름.
    // 연습 시각이 없는 회차(엔진 리포트에 created가 없을 때)만 저장된 시각으로 대신함
    private LocalDateTime rehearsedDate(Attempt attempt) {
        return attempt.getRehearsedAt() != null ? attempt.getRehearsedAt() : attempt.getCreatedAt();
    }

    // 표의 한 줄. values는 회차 순서대로 단위를 붙인 글자, deltaText는 첫 회차 대비 마지막 회차의 변화
    private CompareMetric metric(String key, String label, List<Double> numbers, int decimals,
                                 String unit, String deltaUnit, BadgeLevel deltaLevel) {
        return metric(key, label, numbers, decimals, unit, deltaUnit, deltaLevel, true);
    }

    private CompareMetric metric(String key, String label, List<Double> numbers, int decimals,
                                 String unit, String deltaUnit, BadgeLevel deltaLevel, boolean showDelta) {
        List<String> values = numbers.stream()
                .map(number -> number == null ? NO_VALUE : format(number, decimals) + unit)
                .toList();
        return new CompareMetric(key, label, values, showDelta ? deltaText(numbers, decimals, deltaUnit) : null, deltaLevel);
    }

    // 예 "+13%p", "−34". 회차가 1개이거나 첫·마지막 값이 없으면 null
    private String deltaText(List<Double> numbers, int decimals, String deltaUnit) {
        Double delta = calculateDelta(numbers);
        if (delta == null) {
            return null;
        }
        String sign = delta > 0 ? "+" : delta < 0 ? "−" : "";
        return sign + format(Math.abs(delta), decimals) + deltaUnit;
    }

    // 좋아졌으면 GOOD, 나빠졌으면 BAD. 변화가 없거나 알 수 없으면 판단하지 않음(null)
    private BadgeLevel decideLevel(List<Double> numbers, boolean higherIsBetter) {
        Double delta = calculateDelta(numbers);
        if (delta == null || delta == 0) {
            return null;
        }
        return (delta > 0) == higherIsBetter ? BadgeLevel.GOOD : BadgeLevel.BAD;
    }

    // 마지막 회차 값 − 첫 회차 값
    private Double calculateDelta(List<Double> numbers) {
        if (numbers.size() < 2 || numbers.getFirst() == null || numbers.getLast() == null) {
            return null;
        }
        return numbers.getLast() - numbers.getFirst();
    }

    // 회차마다 값을 하나씩 꺼내 화면에 보이는 자릿수로 반올림 (변화량이 화면에 보이는 숫자끼리의 차와 같도록)
    private List<Double> numbers(List<JsonNode> reports, Function<JsonNode, Double> extractor, int decimals) {
        return reports.stream().map(report -> round(extractor.apply(report), decimals)).toList();
    }

    // report.json의 metrics.{이름}.value
    private Double metricValue(JsonNode report, String name) {
        return number(report.path("metrics").path(name).path("value"));
    }

    // 엔진이 말 속도에 매긴 점수 (items.speech_rate.parts 중 metric이 spm인 것의 score)
    private Double speedScore(JsonNode report) {
        for (JsonNode part : report.path("items").path("speech_rate").path("parts")) {
            if ("spm".equals(part.path("metric").asString(""))) {
                return number(part.path("score"));
            }
        }
        return null;
    }

    // 내용 누락 = 꼭 전달할 메시지 중 전달하지 못한 개수 (messages.checks 중 pass가 false인 것).
    // 발표 건에 메시지를 정해 두지 않았으면 판정 자체가 없어서 null
    private Double omissionCount(JsonNode report) {
        JsonNode checks = report.path("messages").path("checks");
        if (!checks.isArray()) {
            return null;
        }
        int missed = 0;
        for (JsonNode check : checks) {
            if (!check.path("pass").asBoolean(false)) {
                missed++;
            }
        }
        return (double) missed;
    }

    // 다음 회차 코칭 포인트 = 엔진이 마지막 회차 리포트에 적어 둔 다음 목표(goals, 최대 3개)의 문장
    private List<String> coachingPoints(JsonNode lastReport) {
        List<String> points = new ArrayList<>();
        for (JsonNode goal : lastReport.path("goals")) {
            String text = goal.path("text").asString("");
            if (!text.isBlank()) {
                points.add(text);
            }
        }
        return points;
    }

    // 리포트가 없거나 깨져 있어도 비교 화면 전체가 죽지 않게 빈 리포트로 바꿈 (그 회차 값은 "-"로 나감)
    private JsonNode parseReport(Attempt attempt) {
        if (attempt.getReportJson() == null) {
            return jsonMapper.createObjectNode();
        }
        try {
            return jsonMapper.readTree(attempt.getReportJson());
        } catch (JacksonException e) {
            log.warn("리포트를 읽지 못함 attemptId={}", attempt.getId()); // 리포트 내용은 로그에 찍지 않음 (컨벤션 7절)
            return jsonMapper.createObjectNode();
        }
    }

    // 저장해 둔 질의응답 리포트. 없거나 깨졌으면 null (그 회차는 질의응답 숫자 없이)
    private JsonNode parseQaReport(Long attemptId, String json) {
        if (json == null) {
            return null;
        }
        try {
            return jsonMapper.readTree(json);
        } catch (JacksonException e) {
            log.warn("질의응답 리포트를 읽지 못함 attemptId={}", attemptId); // 질문·답 받아쓰기라 내용은 안 찍음
            return null;
        }
    }

    private Double number(JsonNode node) {
        return node.isNumber() ? node.asDouble() : null;
    }

    private Double percent(Double ratio) { // 0~1 → 0~100
        return ratio == null ? null : ratio * 100;
    }

    private Double round(Double value, int decimals) {
        if (value == null) {
            return null;
        }
        double scale = Math.pow(10, decimals);
        return Math.round(value * scale) / scale;
    }

    private String format(double value, int decimals) {
        return String.format(Locale.ROOT, "%." + decimals + "f", value); // 나라 설정과 상관없이 소수점은 "."
    }
}
