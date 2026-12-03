package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportScenes;
import com.captainq.coach.attempt.dto.ReportScenes.CaptureCheck;
import com.captainq.coach.attempt.dto.ReportScenes.CaptureItem;
import com.captainq.coach.attempt.dto.ReportScenes.CoachingOutcome;
import com.captainq.coach.attempt.dto.ReportScenes.Cues;
import com.captainq.coach.attempt.dto.ReportScenes.Emphasis;
import com.captainq.coach.attempt.dto.ReportScenes.Observation;
import com.captainq.coach.attempt.dto.ReportScenes.Plan;
import com.captainq.coach.attempt.dto.ReportScenes.Resolved;
import com.captainq.coach.attempt.dto.ReportScenes.SceneCard;
import com.captainq.coach.attempt.dto.ReportView.Check;
import tools.jackson.databind.JsonNode;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.stream.Stream;

/**
 * report.json → 상황(context)·장면(scenes)·구성 확인 항목(checks) (작업 문서 W3 C5, W-B4). ReportAssembler가 부름.
 * 엔진 칸은 analysis/scenes.py(scene_cards·emphasis·capture_check·resolved_cards), C9 coaching_outcomes,
 * pipeline.py(items.structure.checks). 없는 칸은 null·빈 목록 (0·빈 글자로 바꾸지 않음)
 */
final class ReportScenesReader {

    private static final int CUE_KINDS = 4; // loud · pause_after · pitch · gesture (C4 cues_expected는 늘 4)

    private ReportScenesReader() {
    }

    // 그 회차에 쓴 상황 (예 ["request"]). 엔진 1.x부터 있던 칸이지만 없거나 배열이 아니면 []
    static List<String> context(JsonNode report) {
        return texts(report.path("context"));
    }

    // 장면 칸이 하나도 없으면(scenes.build가 돌기 전 리포트) null
    static ReportScenes scenes(JsonNode report) {
        if (Stream.of("scene_cards", "emphasis", "capture_check", "resolved_cards", "coaching_outcomes")
                .noneMatch(report::has)) {
            return null;
        }
        return new ReportScenes(coachingOutcomes(report.path("coaching_outcomes")),
                cards(report.path("scene_cards")), emphasis(report.path("emphasis")),
                captureCheck(report.path("capture_check")), resolved(report.path("resolved_cards")));
    }

    // items.structure.checks → 확인 항목. 칸이 없으면(옛 리포트) null
    static List<Check> checks(JsonNode item) {
        JsonNode checks = item.path("checks");
        if (!checks.isArray()) {
            return null;
        }
        List<Check> result = new ArrayList<>();
        for (JsonNode check : checks) {
            // wait_after_sec는 P1에만 있음: 칸이 없으면 Java null(응답에서 칸을 뺌), 있으면 숫자 또는 JSON null 그대로
            JsonNode waitAfter = check.get("wait_after_sec");
            result.add(new Check(text(check.path("id")), textOrEmpty(check.path("label")), bool(check.path("pass")),
                    textOrEmpty(check.path("quote")), textOrEmpty(check.path("rejected")), // C5: 글자 칸이라 없으면 ""
                    waitAfter == null || waitAfter.isNumber() || waitAfter.isNull() ? waitAfter : null,
                    integer(check.path("delivered")), integer(check.path("total"))));
        }
        return result;
    }

    /**
     * 고른 목표의 결과. 메시지 ID·고른 목표(kind)·관측(status)이 다 있는 행만 — 화면 타입 CoachingOutcome에 null이 없음 (#343 리뷰).
     * 정렬에 실패한 정상 행(UNAVAILABLE + reason, 시각 null)은 남김. 같은 메시지가 두 번 오면 앞의 정상 행만
     * (W-B4: 같은 messageId의 관측을 중복 표시하지 않음). 불완전한 행은 중복 판단 전에 빼서 뒤의 정상 행을 버리지 않음
     */
    private static List<CoachingOutcome> coachingOutcomes(JsonNode outcomes) {
        List<CoachingOutcome> result = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (JsonNode outcome : outcomes) {
            String messageId = text(outcome.path("message_id"));
            Plan plan = plan(outcome.path("selected_plan"));
            Observation observation = observation(outcome.path("plan_observation"));
            if (messageId == null || plan == null || plan.kind() == null
                    || observation == null || observation.status() == null || !seen.add(messageId)) {
                continue;
            }
            result.add(new CoachingOutcome(messageId, plan, observation,
                    number(outcome.path("t0")), number(outcome.path("t1"))));
        }
        return result;
    }

    private static List<SceneCard> cards(JsonNode cards) {
        List<SceneCard> result = new ArrayList<>();
        for (JsonNode card : cards) {
            result.add(new SceneCard(text(card.path("id")), text(card.path("message_id")),
                    number(card.path("t0")), number(card.path("t1")), text(card.path("observation")),
                    text(card.path("next_action")), json(card.path("basis")),
                    text(card.path("evidence_level")), text(card.path("confidence_badge"))));
        }
        return result;
    }

    /**
     * 전달 단서 행. 같은 메시지 행이 여럿이면 고른 목표·관측은 가장 앞 문장(t0가 가장 작은 행)에만 남김 —
     * 같은 관측이 화면에 두 번 나오지 않게 (W-B4). 문장 행 자체는 엔진 순서대로 다 남김
     */
    private static List<Emphasis> emphasis(JsonNode rows) {
        List<JsonNode> list = new ArrayList<>();
        rows.forEach(list::add);
        Set<Integer> planHolders = planHolders(list);

        List<Emphasis> result = new ArrayList<>();
        for (int i = 0; i < list.size(); i++) {
            JsonNode row = list.get(i);
            JsonNode cues = row.path("cues");
            boolean holdsPlan = planHolders.contains(i);
            result.add(new Emphasis(text(row.path("message_id")), text(row.path("message_text")),
                    number(row.path("t0")), number(row.path("t1")),
                    new Cues(bool(cues.path("loud")), bool(cues.path("pause_after")), bool(cues.path("pitch")),
                            bool(cues.path("gesture"))),
                    holdsPlan ? plan(row.path("selected_plan")) : null,
                    holdsPlan ? observation(row.path("plan_observation")) : null,
                    cueCount(row, "cues_expected", cues), cueCount(row, "cues_measurable", cues),
                    cueCount(row, "cues_observed", cues),
                    text(row.path("observed")), number(row.path("loud_db_delta")), number(row.path("pause_after")),
                    number(row.path("pitch_delta")), row.path("fillers_before").asInt(0),
                    number(row.path("rate_ratio")), number(row.path("pause_before")), texts(row.path("labels"))));
        }
        return result;
    }

    // 고른 목표를 실을 행 번호: 메시지가 없는 행은 그대로, 같은 메시지 행 중에서는 t0가 가장 작은 행 하나
    // (t0가 같거나 둘 다 없으면 앞 행 — #343 리뷰: 동률이면 두 행 모두 목표를 싣던 것)
    private static Set<Integer> planHolders(List<JsonNode> rows) {
        Set<Integer> holders = new HashSet<>();
        for (int i = 0; i < rows.size(); i++) {
            String messageId = text(rows.get(i).path("message_id"));
            if (messageId == null) {
                holders.add(i);
                continue;
            }
            int earliest = i;
            for (int j = 0; j < rows.size(); j++) {
                double candidate = t0(rows.get(j));
                double current = t0(rows.get(earliest));
                if (messageId.equals(text(rows.get(j).path("message_id")))
                        && (candidate < current || (candidate == current && j < earliest))) {
                    earliest = j;
                }
            }
            holders.add(earliest);
        }
        return holders;
    }

    private static double t0(JsonNode row) {
        return row.path("t0").isNumber() ? row.path("t0").asDouble() : Double.MAX_VALUE;
    }

    // 단서 수: 1.9 칸이 있으면 그대로, 없으면(1.8) cues가 있을 때만 cues로 셈 (C5 "cues가 있을 때만 복원")
    private static Integer cueCount(JsonNode row, String field, JsonNode cues) {
        if (row.path(field).isNumber()) {
            return row.path(field).asInt();
        }
        if (!cues.isObject()) {
            return null;
        }
        List<JsonNode> values = Stream.of("loud", "pause_after", "pitch", "gesture").map(cues::path).toList();
        return switch (field) {
            case "cues_expected" -> CUE_KINDS;
            case "cues_measurable" -> (int) values.stream().filter(JsonNode::isBoolean).count();
            default -> (int) values.stream().filter(value -> value.isBoolean() && value.asBoolean()).count();
        };
    }

    private static CaptureCheck captureCheck(JsonNode check) {
        if (!check.isObject()) {
            return null;
        }
        List<CaptureItem> items = new ArrayList<>();
        for (JsonNode item : check.path("items")) {
            items.add(new CaptureItem(text(item.path("kind")), bool(item.path("ok")), json(item.path("value")),
                    text(item.path("message")), item.path("informational").asBoolean(false)));
        }
        return new CaptureCheck(text(check.path("badge")), items);
    }

    private static List<Resolved> resolved(JsonNode resolved) {
        List<Resolved> result = new ArrayList<>();
        for (JsonNode card : resolved) {
            result.add(new Resolved(text(card.path("id")), text(card.path("message_id")),
                    card.path("resolved").asBoolean(false)));
        }
        return result;
    }

    // 엔진 {kind, instruction, anchor_text} → Plan. 안 골랐으면 null
    private static Plan plan(JsonNode plan) {
        if (!plan.isObject()) {
            return null;
        }
        return new Plan(text(plan.path("kind")), text(plan.path("instruction")), text(plan.path("anchor_text")));
    }

    private static Observation observation(JsonNode observation) {
        if (!observation.isObject()) {
            return null;
        }
        return new Observation(text(observation.path("status")), json(observation.path("value")),
                text(observation.path("unit")), text(observation.path("reason")));
    }

    // ── report.json에서 값 꺼내기: 칸이 없거나 타입이 다르면 null ──

    // JSON 그대로 넘기는 칸 (basis·value). 칸이 없거나 JSON null이면 null
    private static JsonNode json(JsonNode node) {
        return node.isMissingNode() || node.isNull() ? null : node;
    }

    private static Double number(JsonNode node) {
        return node.isNumber() ? node.asDouble() : null;
    }

    private static Integer integer(JsonNode node) {
        return node.isNumber() ? node.asInt() : null;
    }

    private static Boolean bool(JsonNode node) {
        return node.isBoolean() ? node.asBoolean() : null;
    }

    private static String text(JsonNode node) {
        return node.isString() ? node.asString() : null;
    }

    private static String textOrEmpty(JsonNode node) {
        return node.isString() ? node.asString() : "";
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
