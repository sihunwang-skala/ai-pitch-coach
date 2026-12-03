package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportView;
import com.captainq.coach.attempt.dto.ReportView.Alert;
import com.captainq.coach.attempt.dto.ReportView.Card;
import com.captainq.coach.attempt.dto.ReportView.Focus;
import com.captainq.coach.attempt.dto.ReportView.Header;
import com.captainq.coach.attempt.dto.ReportView.Item;
import com.captainq.coach.attempt.dto.ReportView.MetricRange;
import com.captainq.coach.attempt.dto.ReportView.RangeMetric;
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
import java.util.Map;
import java.util.Objects;
import java.util.stream.Stream;

/**
 * 발표 리포트 계산 규칙 — 저장해 둔 엔진 report.json(Attempt.reportJson)에서 화면에 필요한 것만 골라 ReportView로 바꾼다.
 * 칸 설명은 ai/analysis-engine/docs/report_json_형식_1.0.md, 화면 요소별 출처는 노션 명세 4절.
 * 리포트마다 없는 칸이 있을 수 있어서(옛 형식, 발표 자료 없이 분석 등) 없는 값은 null·빈 리스트로 둔다.
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class ReportAssembler {

    // 항목 점수 표시 순서 (회차 비교 CompareRoundReader도 같은 순서). jsonb는 키 순서를 보존하지 않고(키 길이 → 글자 순으로 다시 정렬) 저장해서
    // 엔진이 준 순서를 믿을 수 없음 → 카드처럼 여기서 고정. 목록에 없는 새 항목은 맨 뒤에
    public static final List<String> ITEM_ORDER =
            List.of("speech_rate", "delivery", "confidence", "tone_manner", "structure");

    // 지표 점수가 이 값이면 기준 안 (엔진 scoring.part_score: 만점 기준을 채우면 5점). 미만이면 기준 밖
    private static final double IN_RANGE_SCORE = 5.0;

    private final JsonMapper jsonMapper;

    // attemptsOfProposal: 같은 제안의 회차 전체 (회차별 종합 점수 꺾은선에 쓸 회차를 여기서 고름)
    public ReportView assemble(Attempt attempt, String proposalTitle, Integer presentationMinutes, Long videoId,
                               List<Attempt> attemptsOfProposal) {
        JsonNode report = parseReport(attempt);
        return new ReportView(header(attempt, report, proposalTitle, presentationMinutes, videoId),
                score(attempt, report, attemptsOfProposal),
                cards(report), items(report), metricRange(report), alerts(report),
                ReportEvidenceReader.read(report), SlideTimelineReader.read(report),
                ReportScenesReader.context(report), ReportScenesReader.scenes(report));
    }

    /**
     * 5점 점수 → 100점: (점수 − 1) ÷ 4 × 100, 반올림. 없으면 null.
     * 엔진 scoring.total_100(#96)과 같은 식 — 1점이 0점이라 "만점의 몇 %"로 읽힘 (×20이면 최저가 20점).
     * 저장된 5점 점수로 계산해서, 100점 칸이 없는 옛 리포트(형식 1.4 이전)와 새 리포트가 같은 규칙이 됨.
     * +1e-9: 4.1 − 1이 컴퓨터에선 3.0999…라 77.5가 77.4999…로 계산돼 77로 내려감 → 아주 작은 값을 더해 78로 (엔진과 같은 처리)
     */
    public static Integer toHundred(Double score) { // 회차 비교·내 제안 카드의 최근 점수(ProposalProgress)도 같은 식
        return score == null ? null : (int) Math.round((score - 1) / 4 * 100 + 1e-9);
    }

    // 점수 영역: 이번 회차 100점, 몇 개 항목으로 낸 총점인지, 회차별 종합 점수
    private ReportView.Score score(Attempt attempt, JsonNode report, List<Attempt> attemptsOfProposal) {
        JsonNode basis = report.path("total_basis"); // 형식 1.4: {used, of}
        Integer basisUsed = basis.path("used").isNumber() ? basis.path("used").asInt() : totalItems(attempt).size();
        Integer basisOf = basis.path("of").isNumber() ? basis.path("of").asInt() : null; // 옛 리포트는 기준표 없이 알 수 없음
        List<ReportView.ScorePoint> history = scoreHistory(attempt, attemptsOfProposal).stream()
                .map(each -> new ReportView.ScorePoint(each.getId(), each.getAttemptNo(),
                        toHundred(each.getTotalScore())))
                .toList();
        return new ReportView.Score(toHundred(attempt.getTotalScore()), basisUsed, basisOf, history);
    }

    /**
     * 회차별 종합 점수 꺾은선에 넣을 회차들 — 지금 회차와 점수를 나란히 둘 수 있는 회차만, 회차 순 (지금 회차 포함).
     * 남기는 회차: 분석이 끝났고(DONE), 지금 회차 이하이고(3회차 리포트에 4회차는 안 나옴),
     * 기준표 버전이 같고(#95처럼 기준이 바뀌면 점수를 나란히 못 둠), 총점에 들어간 항목이 같음
     * (영상만 올린 회차는 2개 항목 평균이라 4개 항목 평균인 회차와 잇지 않음, 회차 비교 화면과 같은 규칙)
     */
    public List<Attempt> scoreHistory(Attempt current, List<Attempt> attemptsOfProposal) {
        List<String> currentItems = totalItems(current); // 회차마다 다시 꺼내지 않게 한 번만
        return attemptsOfProposal.stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE)
                .filter(attempt -> attempt.getAttemptNo() <= current.getAttemptNo())
                // 기준표 버전은 null일 수 있어서 Objects.equals
                .filter(attempt -> Objects.equals(attempt.getRubricVersion(), current.getRubricVersion()))
                .filter(attempt -> totalItems(attempt).equals(currentItems))
                .sorted(Comparator.comparingInt(Attempt::getAttemptNo))
                .toList();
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
        return totalItemsIn(report);
    }

    public static List<String> totalItemsIn(JsonNode report) {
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
        keys.sort(Comparator.comparingInt(ReportAssembler::orderOf)); // jsonb는 키 순서를 보존하지 않아서 ITEM_ORDER 순서로
        return keys;
    }

    // 헤더는 가져올 때 Attempt 칸으로 꺼내 둔 값을 씀. 초과 시간·총점 보류만 report.json에서 (리포트 종합 평가, #305 은주 님)
    private Header header(Attempt attempt, JsonNode report, String proposalTitle, Integer presentationMinutes,
                          Long videoId) {
        return new Header(attempt.getId(), attempt.getAttemptNo(), proposalTitle, attempt.getRehearsedAt(),
                attempt.getDurationSec(), attempt.getTotalScore(), attempt.getRubricVersion(),
                presentationMinutes, videoId, number(report.path("time").path("over_sec")),
                text(report.path("score_hold").path("message")));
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

    // 항목 점수. report.json의 items = { "speech_rate": {label, score, in_total, evidence[], focus{…}, parts[], comment, tip}, … }
    private List<Item> items(JsonNode report) {
        List<Item> items = new ArrayList<>();
        // in_total이 없으면 총점에 들어가는 항목으로 봄 (엔진은 총점에서 뺄 때만 false를 줌)
        for (var entry : report.path("items").properties()) {
            String key = entry.getKey(); // 예 "speech_rate"
            JsonNode item = entry.getValue(); // {label, score, in_total, evidence, focus …}
            Double score = number(item.path("score"));
            JsonNode score100 = item.path("score_100"); // 형식 1.4. 없으면 같은 식으로 계산
            items.add(new Item(key,
                    text(item.path("label")), score,
                    !item.path("in_total").isBoolean() || item.path("in_total").asBoolean(),
                    texts(item.path("evidence")), improveCount(report, key),
                    score100.isNumber() ? Integer.valueOf(score100.asInt()) : toHundred(score),
                    focus(item.path("focus")),
                    measuredMetrics(key, item), unmeasuredLabels(item),
                    text(item.path("comment")), text(item.path("tip")),
                    "structure".equals(key) ? ReportScenesReader.checks(item) : null // 확인 항목은 구성 항목만 (C5)
            ));
        }
        items.sort(Comparator.comparingInt(item -> orderOf(item.key()))); // 정렬이 안정적이라 새 항목끼리는 원래 순서 유지
        return items;
    }

    // 이 항목에서 잰 지표 전부, 엔진 parts 순서 (항목 카드의 "말 빠르기 328음절/분 · 기준 260~300" 줄)
    // metricRange와 달리 총점 제외 항목(구성·메시지)도 넣음 — 시험 중이어도 카드에는 잰 값을 보여 줌
    private List<RangeMetric> measuredMetrics(String itemKey, JsonNode item) {
        List<RangeMetric> metrics = new ArrayList<>();
        for (JsonNode part : item.path("parts")) {
            if (part.path("score").isNumber()) { // 못 잰 지표(score가 null)는 뺌
                metrics.add(rangeMetric(itemKey, part));
            }
        }
        return metrics;
    }

    // 이 항목에서 못 잰 지표 이름 (parts 중 score가 null인 것). 엔진 items.{id}.missing과 같은 값인데,
    // missing 칸이 없던 옛 리포트도 같게 보이도록 parts에서 직접 셈
    // 엔진은 잰 지표 비중이 절반 이상이면 점수를 내서, 일부만 재도 점수가 있음 → 카드에 "일부만 측정"으로 알려 주려고 씀
    private List<String> unmeasuredLabels(JsonNode item) {
        List<String> labels = new ArrayList<>();
        for (JsonNode part : item.path("parts")) {
            if (!part.path("score").isNumber() && part.path("label").isString()) {
                labels.add(part.path("label").asString());
            }
        }
        return labels;
    }

    private static int orderOf(String itemKey) {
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

    // 지표 기준 범위 (요약 카드 "범위 밖 지표"). report.json의 items.{항목}.parts[] = {metric, label, value_text, target, score}
    // 지표 점수 5점 = 기준 안, 5점 미만 = 기준 밖. 엔진이 "가장 고칠 지표"(focus)를 고르는 규칙(scoring.pick_focus)과 같음
    private MetricRange metricRange(JsonNode report) {
        // 세는 항목: 총점에 들어가고(in_total이 false가 아님) 항목 점수가 있는 것 → "구성·메시지"(시험 중)와 측정 불가 항목은 뺌
        // 잰 지표 = parts 중 score가 숫자인 것, 그중 IN_RANGE_SCORE 미만이 기준 밖. 기준 밖은 점수가 낮은 것(기준에서 먼 것)부터
        int measuredCount = 0;
        List<RangeMetric> outside = new ArrayList<>();
        List<RangeMetric> metrics = new ArrayList<>();

        for (Map.Entry<String, JsonNode> entry : report.path("items").properties()) {
            String key = entry.getKey();
            JsonNode item = entry.getValue();
            // 총점 제외 항목: in_total 칸이 있고, 그 값이 false (칸이 없으면 총점에 들어가는 항목)
            if (item.path("in_total").isBoolean() &&
                    !item.path("in_total").asBoolean()) {
                continue;
            }
            // 측정 불가 항목: 항목 점수가 없음
            if (!item.path("score").isNumber()) continue;

            for (JsonNode part : item.path("parts")) {
                JsonNode score = part.path("score");
                if (score.isNumber()) {
                    measuredCount++;
                    RangeMetric metric = rangeMetric(key, part);
                    metrics.add(metric);
                    if (!metric.inRange()) outside.add(metric);
                }
            }
        }
        metrics.sort(Comparator.comparingInt(metric -> orderOf(metric.item())));
        outside.sort(Comparator.comparing(RangeMetric::score));
        return new MetricRange(measuredCount, outside, metrics);
    }

    // parts[] 하나(잰 지표) → 지표 한 줄. 점수가 IN_RANGE_SCORE 이상이면 기준 안
    private RangeMetric rangeMetric(String itemKey, JsonNode part) {
        Double score = number(part.path("score"));
        return new RangeMetric(text(part.path("metric")), itemKey, text(part.path("label")),
                text(part.path("value_text")), text(part.path("target")), score,
                score != null && score >= IN_RANGE_SCORE);
    }

    // 구간별 피드백. report.json의 findings[] → 시작 시각 순
    private List<Alert> alerts(JsonNode report) {
        List<Alert> alerts = new ArrayList<>();
        for (JsonNode finding : report.path("findings")) {
            JsonNode slide = finding.path("slide");
            Double start = number(finding.path("start"));
            Integer engineSlide = slide.isNumber() ? slide.asInt() : null;
            alerts.add(new Alert(
                    text(finding.path("code")),
                    text(finding.path("type")),
                    text(finding.path("item")),
                    SlideTimelineReader.pageAt(report.path("slides"), engineSlide, start), // 영상에서 찾은 장은 쪽 번호로
                    start,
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

    private static List<String> texts(JsonNode array) {
        List<String> texts = new ArrayList<>();
        for (JsonNode element : array) {
            if (element.isString()) {
                texts.add(element.asString());
            }
        }
        return texts;
    }
}
