package com.captainq.coach.attempt;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.MissingNode;

/**
 * 끝난 회차의 report.json → 제안 홈에 쓸 숫자 몇 개(ReportDigest).
 * 계산 규칙은 리포트 화면과 같음: 군말 횟수는 ReportAssembler.fillerCard, 메시지 누락은 회차 비교(pass가 true가 아니면 누락),
 * 기준 안 여부는 ReportAssembler.rangeMetric(지표 점수 5점 = 기준 안)
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class ReportDigestReader {

    private static final double IN_RANGE_SCORE = 5.0;
    private static final String FILLER_METRIC = "filler_per_min";

    private final JsonMapper jsonMapper;

    // 리포트가 없거나 읽지 못하면 숫자 칸은 모두 null (홈 화면 전체를 실패시키지 않음)
    public ReportDigest read(Attempt attempt) {
        JsonNode report = parse(attempt);
        JsonNode checks = report.path("messages").path("checks");
        Integer delivered = null;
        Integer total = null;
        String firstMissed = null;
        if (checks.isArray() && !checks.isEmpty()) {
            delivered = 0;
            total = checks.size();
            for (JsonNode check : checks) {
                if (check.path("pass").asBoolean(false)) {
                    delivered++;
                } else if (firstMissed == null) {
                    firstMissed = text(check.path("text"));
                }
            }
        }
        return new ReportDigest(attempt.getId(), attempt.getAttemptNo(), attempt.getDurationSec(),
                delivered, total, firstMissed, fillerCount(report), fillerInRange(report));
    }

    // metrics.filler_count(숫자 또는 {value}), 없으면 events.fillers 개수 (ReportAssembler.fillerCard와 같음)
    private Integer fillerCount(JsonNode report) {
        JsonNode count = report.path("metrics").path("filler_count");
        if (count.isNumber()) {
            return (int) Math.round(count.asDouble());
        }
        if (count.path("value").isNumber()) {
            return (int) Math.round(count.path("value").asDouble());
        }
        JsonNode fillers = report.path("events").path("fillers");
        return fillers.isArray() ? fillers.size() : null;
    }

    // items 중 filler_per_min 지표를 찾아 점수 5점이면 기준 안. 못 잰 지표(점수 null)면 null
    private Boolean fillerInRange(JsonNode report) {
        for (JsonNode item : report.path("items")) {
            for (JsonNode part : item.path("parts")) {
                if (FILLER_METRIC.equals(text(part.path("metric")))) {
                    JsonNode score = part.path("score");
                    return score.isNumber() ? score.asDouble() >= IN_RANGE_SCORE : null;
                }
            }
        }
        return null;
    }

    private String text(JsonNode node) {
        return node.isString() ? node.asString() : null;
    }

    private JsonNode parse(Attempt attempt) {
        if (attempt.getReportJson() == null) {
            return MissingNode.getInstance();
        }
        try {
            return jsonMapper.readTree(attempt.getReportJson());
        } catch (JacksonException e) {
            log.warn("저장된 리포트를 읽지 못함 (제안 홈): attemptId={}", attempt.getId()); // 원본 내용은 찍지 않음
            return MissingNode.getInstance();
        }
    }
}
