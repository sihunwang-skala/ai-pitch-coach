package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportView;
import com.captainq.coach.attempt.dto.ReportView.Alert;
import com.captainq.coach.attempt.dto.ReportView.Card;
import com.captainq.coach.attempt.dto.ReportView.Focus;
import com.captainq.coach.attempt.dto.ReportView.Header;
import com.captainq.coach.attempt.dto.ReportView.Item;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

/**
 * 발표 리포트 계산 규칙 — 저장해 둔 엔진 report.json(Attempt.reportJson)에서 화면에 필요한 것만 골라 ReportView로 바꾼다.
 * 칸 설명은 ai/analysis-engine/docs/report_json_형식_1.0.md, 화면 요소별 출처는 노션 명세 4절.
 * 리포트마다 없는 칸이 있을 수 있어서(옛 형식, 발표 자료 없이 분석 등) 없는 값은 null·빈 리스트로 둔다.
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class ReportAssembler {

    // 항목 점수 표시 순서. jsonb는 키 순서를 보존하지 않고(키 길이 → 글자 순으로 다시 정렬) 저장해서
    // 엔진이 준 순서를 믿을 수 없음 → 카드처럼 여기서 고정. 목록에 없는 새 항목은 맨 뒤에
    private static final List<String> ITEM_ORDER =
            List.of("speech_rate", "delivery", "confidence", "tone_manner", "structure");

    private final JsonMapper jsonMapper;

    public ReportView assemble(Attempt attempt, String proposalTitle, Integer presentationMinutes, Long videoId) {
        JsonNode report = parseReport(attempt);
        return new ReportView(header(attempt, proposalTitle, presentationMinutes, videoId),
                cards(report), items(report), alerts(report));
    }

    /**
     * 총점에 실제로 들어간 항목 id 목록 (엔진 report.json 1.3의 total_items).
     * 감지 결과 없이 올린 회차는 ["speech_rate", "delivery"]처럼 짧아서, 회차 비교는 이 목록이 같은 회차끼리만 총점을 잇는다.
     * 리포트가 없는 회차(업로드 중·분석 중·실패)는 빈 목록.
     */
    public List<String> totalItems(Attempt attempt) {
        if (attempt.getReportJson() == null) {
            return List.of();
        }
        JsonNode report;
        try {
            report = parseReport(attempt);
        } catch (BusinessException e) {
            // 깨진 회차 하나 때문에 회차 목록 전체가 실패하지 않게 그 회차만 빈 목록 (그 회차 리포트를 열면 그때 에러)
            return List.of();
        }

        JsonNode totalItems = report.path("total_items");
        if (totalItems.isArray()) { // 1.3부터 엔진이 준 목록 (path()는 칸이 없어도 null이 아니라 빈 노드를 줌)
            return texts(totalItems);
        }

        // 1.3 이전 리포트: 엔진과 같은 규칙(scoring.total_items)으로 직접 계산 — 점수가 있고 in_total이 false가 아닌 항목
        List<String> keys = new ArrayList<>();
        for (var entry : report.path("items").properties()) {
            JsonNode item = entry.getValue();
            boolean scored = item.path("score").isNumber();
            boolean inTotal = !item.path("in_total").isBoolean() || item.path("in_total").asBoolean(); // 없으면 넣는 항목
            if (scored && inTotal) {
                keys.add(entry.getKey());
            }
        }
        keys.sort(Comparator.comparingInt(this::orderOf)); // jsonb는 키 순서를 보존하지 않아서 ITEM_ORDER 순서로
        return keys;
    }

    // 헤더는 report.json을 다시 읽지 않고, 가져올 때 Attempt 칸으로 꺼내 둔 값을 씀
    private Header header(Attempt attempt, String proposalTitle, Integer presentationMinutes, Long videoId) {
        return new Header(attempt.getId(), attempt.getAttemptNo(), proposalTitle, attempt.getRehearsedAt(),
                attempt.getDurationSec(), attempt.getTotalScore(), attempt.getRubricVersion(),
                presentationMinutes, videoId);
    }

    // 지표 카드 5개 (순서 고정)
    private List<Card> cards(JsonNode report) {
        List<Card> cards = new ArrayList<>();
        cards.add(metricCard(report, "speechRate", "평균 말 속도", "spm"));
        cards.add(metricCard(report, "gaze", "시선 유지율", "gaze_front_ratio"));
        cards.add(metricCard(report, "midPause", "문장 중간 긴 멈춤", "hesitation_per_min"));
        cards.add(fillerCard(report));
        cards.add(missingCard(report));
        return cards;
    }

    // 엔진이 값과 글자를 같이 주는 지표 → 카드. report.json의 metrics.{이름} = {value, label, text}
    private Card metricCard(JsonNode report, String key, String label, String metricName) {
        JsonNode metric = report.path("metrics").path(metricName);
        return new Card(key, label, text(metric.path("text")), number(metric.path("value")), null, null);
    }

    // 군말 횟수. metrics.filler_count가 없으면(옛 리포트) events.fillers 개수로 셈
    private Card fillerCard(JsonNode report) {
        JsonNode fillerCount = report.path("metrics").path("filler_count");
        Double count = fillerCount.isNumber() ? number(fillerCount) : number(fillerCount.path("value"));
        if (count == null && report.path("events").path("fillers").isArray()) {
            count = (double) report.path("events").path("fillers").size();
        }
        return new Card("filler", "군말", count == null ? null : Math.round(count) + "회", count, null, null);
    }

    // 내용 누락 = 꼭 전달할 메시지 중 전달하지 못한 개수. 메시지를 정하지 않은 발표면 null
    // 회차 비교(CompareAssembler)와 같은 규칙: pass가 true가 아니면(false거나 없으면) 누락으로 셈
    private Card missingCard(JsonNode report) {
        JsonNode checks = report.path("messages").path("checks");
        if (!checks.isArray()) {
            return new Card("missing", "내용 누락", null, null, null, null);
        }
        int missingCount = 0;
        for (JsonNode check : checks) {
            if (!check.path("pass").asBoolean(false)) {
                missingCount++;
            }
        }
        return new Card("missing", "내용 누락", missingCount + "곳", (double) missingCount, null, null);
    }

    // 항목 점수. report.json의 items = { "speech_rate": {label, score, in_total, evidence[], focus{…}}, … }
    private List<Item> items(JsonNode report) {
        List<Item> items = new ArrayList<>();
        // in_total이 없으면 총점에 들어가는 항목으로 봄 (엔진은 총점에서 뺄 때만 false를 줌)
        for (var entry : report.path("items").properties()) {
            String key = entry.getKey(); // 예 "speech_rate"
            JsonNode item = entry.getValue(); // {label, score, in_total, evidence, focus …}
            items.add(new Item(key,
                    text(item.path("label")), number(item.path("score")),
                    !item.path("in_total").isBoolean() || item.path("in_total").asBoolean(),
                    texts(item.path("evidence")), improveCount(report, key), focus(item.path("focus"))
            ));
        }
        items.sort(Comparator.comparingInt(item -> orderOf(item.key()))); // 정렬이 안정적이라 새 항목끼리는 원래 순서 유지
        return items;
    }

    private int orderOf(String itemKey) {
        int index = ITEM_ORDER.indexOf(itemKey);
        return index < 0 ? ITEM_ORDER.size() : index;
    }

    // 그 항목에 속한 고칠 구간 수 — "5.0점인데 고칠 구간 3곳"처럼 점수와 경고를 같이 보여 주려고
    private int improveCount(JsonNode report, String itemKey) {
        int count = 0;
        for (JsonNode finding : report.path("findings")) {
            if (itemKey.equals(text(finding.path("item"))) && "improve".equals(text(finding.path("type")))) {
                count++;
            }
        }
        return count;
    }

    // 이 항목에서 가장 고칠 지표. 엔진이 안 줬으면 null
    private Focus focus(JsonNode focus) {
        if (!focus.isObject()) {
            return null;
        }
        return new Focus(text(focus.path("metric")), text(focus.path("label")), text(focus.path("value_text")),
                text(focus.path("target")), number(focus.path("score")));
    }

    // 구간별 피드백. report.json의 findings[] → 시작 시각 순
    private List<Alert> alerts(JsonNode report) {
        List<Alert> alerts = new ArrayList<>();
        for (JsonNode finding : report.path("findings")) {
            JsonNode slide = finding.path("slide");
            alerts.add(new Alert(
                    text(finding.path("code")),
                    text(finding.path("type")),
                    text(finding.path("item")),
                    slide.isNumber() ? slide.asInt() : null,
                    number(finding.path("start")),
                    number(finding.path("end")),
                    text(finding.path("text")),
                    text(finding.path("tip"))));
        }
        alerts.sort(Comparator.comparing(Alert::startSec, Comparator.nullsLast(Comparator.naturalOrder())));
        return alerts;
    }

    private JsonNode parseReport(Attempt attempt) {
        if (attempt.getReportJson() == null) {
            throw new BusinessException(ErrorCode.REPORT_NOT_READY);
        }
        try {
            return jsonMapper.readTree(attempt.getReportJson());
        } catch (JacksonException e) {
            log.warn("저장된 리포트를 읽지 못함: attemptId={}", attempt.getId()); // 원본 내용은 찍지 않음 (7절)
            throw new BusinessException(ErrorCode.UNSUPPORTED_SCHEMA);
        }
    }

    // ── report.json에서 값 꺼내기: 칸이 없거나 타입이 다르면 null (0·빈 글자로 바꾸지 않음) ──

    private Double number(JsonNode node) {
        return node.isNumber() ? node.asDouble() : null;
    }

    private String text(JsonNode node) {
        return node.isString() ? node.asString() : null;
    }

    private List<String> texts(JsonNode array) {
        List<String> texts = new ArrayList<>();
        for (JsonNode element : array) {
            if (element.isString()) {
                texts.add(element.asString());
            }
        }
        return texts;
    }
}
