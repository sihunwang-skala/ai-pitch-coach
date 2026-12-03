package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportScenes;
import com.captainq.coach.attempt.dto.ReportScenes.CoachingOutcome;
import com.captainq.coach.attempt.dto.ReportScenes.Emphasis;
import com.captainq.coach.attempt.dto.ReportScenes.SceneCard;
import com.captainq.coach.attempt.dto.ReportView;
import com.captainq.coach.attempt.dto.ReportView.Check;
import com.captainq.coach.attempt.dto.ReportView.Item;
import com.captainq.coach.proposal.Proposal;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

/**
 * 리포트 장면·체크 (작업 문서 W3 C5, W-B4). report.json 1.9 조각 → ReportView.context·scenes·items[].checks.
 * 엔진 1.9 칸은 ai/analysis-engine/analysis/scenes.py와 #331(W-J1)·#329(W-E7)·C9 계약 예시대로 만든 가짜 JSON
 */
class ReportScenesTest {

    private static final String PAUSE_PLAN = """
            {"kind": "PAUSE", "instruction": "조건을 말한 뒤 0.5초 쉬고 조치를 말해 보세요",
             "anchor_text": "정답률 기준은 95% 이상이고"}""";
    private static final String OBSERVED = """
            {"status": "OBSERVED", "value": 0.7, "unit": "초", "reason": null}""";

    // 1.9 리포트 조각: 청중 참여형, 장면 칸 전부
    private static final String REPORT_1_9 = """
            {
              "schemaVersion": "1.9", "status": "DONE", "context": ["engagement"],
              "items": {
                "speech_rate": {"label": "발화 속도", "score": 4.7},
                "structure": {"label": "구성·메시지", "score": 4.0, "in_total": false, "evidence": [],
                  "checks": [
                    {"id": "S1", "label": "메시지 전달", "pass": true, "quote": "", "rejected": "", "delivered": 2, "total": 3},
                    {"id": "P1", "label": "청중에게 묻기", "pass": true, "quote": "여러분은 어떻게 하시나요?",
                     "rejected": "", "wait_after_sec": 0, "method": "llm"},
                    {"id": "P2", "label": "반응 받아 이어 가기", "pass": null, "quote": "", "rejected": "혼자 찍은 연습"}
                  ]}
              },
              "scene_cards": [
                {"id": "quiet_message", "message_id": "M1", "t0": 161.2, "t1": 166.9,
                 "observation": "핵심 내용에서 주변보다 음량이 작았어요.", "next_action": "이 문장을 한 단계 크게 말해 보세요.",
                 "basis": {"loud_db_delta": -4.2}, "evidence_level": "측정", "confidence_badge": "상", "opening": false}
              ],
              "emphasis": [
                {"message_id": "M1", "message_text": "정답률 기준은 95%% 이상이고 미달하면 재학습합니다",
                 "t0": 161.2, "t1": 166.9, "loud_db_delta": -4.2, "pause_after": 0.7, "pitch_delta": null, "gesture": null,
                 "fillers_before": 1, "cues": {"loud": false, "pause_after": true, "pitch": null, "gesture": null},
                 "cue_count": "1/2", "observed": "‘정답률 기준은 95%% 이상이고 …’라고 말할 때 문장 뒤에 짧게 쉬었어요",
                 "aligned": true, "cues_expected": 4, "cues_measurable": 2, "cues_observed": 1,
                 "rate_ratio": 1.31, "pause_before": 0.4, "labels": ["수치 전달", "도입"],
                 "selected_plan": %1$s, "plan_observation": %2$s},
                {"message_id": null, "message_text": null, "t0": 200.0, "t1": 203.5,
                 "loud_db_delta": null, "pause_after": null, "pitch_delta": null, "gesture": null, "fillers_before": 0,
                 "cues": {"loud": null, "pause_after": null, "pitch": null, "gesture": null}, "cue_count": null,
                 "observed": "‘300건’이라고 말할 때 잴 수 있는 강조 단서가 없었어요", "aligned": null,
                 "cues_expected": 4, "cues_measurable": 0, "cues_observed": 0,
                 "rate_ratio": null, "pause_before": null, "labels": ["수치 전달"],
                 "selected_plan": null, "plan_observation": null}
              ],
              "capture_check": {"badge": "양호", "items": [
                {"kind": "speech_background_db", "ok": null, "value": 12.3, "message": "발화 음량 참고값", "informational": true},
                {"kind": "face", "ok": true, "value": 0.98, "message": "측정 범위 안"}
              ]},
              "resolved_cards": [
                {"id": "quiet_message", "message_id": "M1", "resolved": true,
                 "before": {"loud_db_delta": -4.2}, "after": {"loud_db_delta": -1.0}}
              ],
              "coaching_outcomes": [
                {"message_id": "M1", "selected_plan": %1$s, "plan_observation": %2$s, "t0": 161.2, "t1": 166.9},
                {"message_id": "M2", "selected_plan": %1$s,
                 "plan_observation": {"status": "UNAVAILABLE", "value": null, "unit": null, "reason": "메시지를 발화에서 찾지 못함"},
                 "t0": null, "t1": null}
              ]
            }
            """.formatted(PAUSE_PLAN, OBSERVED);

    // 1.8 리포트: 장면 칸은 있지만 1.9 새 칸(message_text, cues_*, rate_ratio, pause_before, labels, 선택 계획)과 context·checks가 없음
    private static final String REPORT_1_8 = """
            {
              "schemaVersion": "1.8", "status": "DONE",
              "items": {"structure": {"label": "구성·메시지", "score": 4.0, "in_total": false, "evidence": []}},
              "scene_cards": [],
              "emphasis": [
                {"message_id": "m1", "t0": 10.0, "t1": 14.0, "loud_db_delta": 3.4, "pause_after": 1.6, "pitch_delta": null,
                 "gesture": false, "fillers_before": 0,
                 "cues": {"loud": true, "pause_after": false, "pitch": null, "gesture": false},
                 "cue_count": "1/3", "observed": "‘하루 370통’이라고 말할 때 주변보다 음량이 컸어요", "aligned": true}
              ],
              "capture_check": {"badge": "확인 필요", "items": [{"kind": "other_people", "ok": false, "value": 2, "message": "한 명만 나오게 찍어 주세요"}]},
              "resolved_cards": []
            }
            """;

    // 장면 칸이 생기기 전 리포트
    private static final String REPORT_OLD = """
            {"schemaVersion": "1.4", "status": "DONE",
             "items": {"speech_rate": {"label": "발화 속도", "score": 4.7}}}
            """;

    private final JsonMapper jsonMapper = JsonMapper.builder().build();
    private final ReportAssembler assembler = new ReportAssembler(jsonMapper);

    @Test
    void 상황은_리포트_context를_그대로_싣고_옛_리포트는_빈_목록() {
        assertThat(view(REPORT_1_9).context()).containsExactly("engagement");
        assertThat(view(REPORT_1_8).context()).isEmpty();
        assertThat(view("{\"context\": null}").context()).isEmpty();
    }

    @Test
    void 장면_카드는_엔진_scene_cards를_camelCase로() {
        SceneCard card = view(REPORT_1_9).scenes().cards().getFirst();

        assertThat(card).extracting(SceneCard::id, SceneCard::messageId, SceneCard::t0, SceneCard::t1,
                        SceneCard::observation, SceneCard::nextAction, SceneCard::evidenceLevel, SceneCard::confidenceBadge)
                .containsExactly("quiet_message", "M1", 161.2, 166.9, "핵심 내용에서 주변보다 음량이 작았어요.",
                        "이 문장을 한 단계 크게 말해 보세요.", "측정", "상");
        assertThat(card.basis().path("loud_db_delta").asDouble()).isEqualTo(-4.2); // basis는 JSON 그대로
    }

    @Test
    void 전달_단서는_1_9_새_칸까지_전부_옮김() {
        Emphasis row = view(REPORT_1_9).scenes().emphasis().getFirst();

        assertThat(row.messageId()).isEqualTo("M1");
        assertThat(row.messageText()).isEqualTo("정답률 기준은 95% 이상이고 미달하면 재학습합니다");
        assertThat(row.t0()).isEqualTo(161.2);
        assertThat(row.t1()).isEqualTo(166.9);
        assertThat(row.cues()).isEqualTo(new ReportScenes.Cues(false, true, null, null));
        assertThat(row.cuesExpected()).isEqualTo(4);
        assertThat(row.cuesMeasurable()).isEqualTo(2);
        assertThat(row.cuesObserved()).isEqualTo(1);
        assertThat(row.observed()).startsWith("‘정답률 기준은");
        assertThat(row.loudDbDelta()).isEqualTo(-4.2);
        assertThat(row.pauseAfter()).isEqualTo(0.7);
        assertThat(row.pitchDelta()).isNull();
        assertThat(row.fillersBefore()).isEqualTo(1);
        assertThat(row.rateRatio()).isEqualTo(1.31);
        assertThat(row.pauseBefore()).isEqualTo(0.4);
        assertThat(row.labels()).containsExactly("수치 전달", "도입");
        assertThat(row.selectedPlan()).isEqualTo(
                new ReportScenes.Plan("PAUSE", "조건을 말한 뒤 0.5초 쉬고 조치를 말해 보세요", "정답률 기준은 95% 이상이고"));
        assertThat(row.planObservation().status()).isEqualTo("OBSERVED");
        assertThat(row.planObservation().value().asDouble()).isEqualTo(0.7);
        assertThat(row.planObservation().unit()).isEqualTo("초");
        assertThat(row.planObservation().reason()).isNull();
    }

    @Test
    void 숫자만_있는_문장은_메시지_칸이_null() {
        Emphasis row = view(REPORT_1_9).scenes().emphasis().get(1);

        assertThat(row.messageId()).isNull();
        assertThat(row.messageText()).isNull();
        assertThat(row.selectedPlan()).isNull();
        assertThat(row.planObservation()).isNull();
        assertThat(row.rateRatio()).isNull();
        assertThat(row.pauseBefore()).isNull();
    }

    @Test
    void 촬영_점검과_고쳐진_장면() {
        ReportScenes scenes = view(REPORT_1_9).scenes();

        assertThat(scenes.captureCheck().badge()).isEqualTo("양호");
        assertThat(scenes.captureCheck().items())
                .extracting("kind", "ok", "message", "informational")
                .containsExactly(tuple("speech_background_db", null, "발화 음량 참고값", true),
                        tuple("face", true, "측정 범위 안", false)); // informational 칸이 없으면 false
        assertThat(scenes.captureCheck().items().getFirst().value().asDouble()).isEqualTo(12.3);
        assertThat(scenes.resolved()).extracting("id", "messageId", "resolved")
                .containsExactly(tuple("quiet_message", "M1", true));
    }

    @Test
    void 사전_코칭_결과는_정렬_실패도_남고_시각만_null() {
        List<CoachingOutcome> outcomes = view(REPORT_1_9).scenes().coachingOutcomes();

        assertThat(outcomes).extracting(CoachingOutcome::messageId, CoachingOutcome::t0, CoachingOutcome::t1)
                .containsExactly(tuple("M1", 161.2, 166.9), tuple("M2", null, null));
        assertThat(outcomes.get(1).selectedPlan().kind()).isEqualTo("PAUSE");
        assertThat(outcomes.get(1).planObservation().status()).isEqualTo("UNAVAILABLE");
        assertThat(outcomes.get(1).planObservation().value()).isNull();
        assertThat(outcomes.get(1).planObservation().reason()).isEqualTo("메시지를 발화에서 찾지 못함");
    }

    @Test
    void 같은_메시지의_관측은_한_번만() { // W5 W-B4: 동일 messageId의 정렬된 관측을 중복 표시하지 않음
        String report = """
                {"scene_cards": [],
                 "emphasis": [
                   {"message_id": "M3", "t0": 75.0, "t1": 78.0, "selected_plan": %1$s, "plan_observation": %2$s},
                   {"message_id": "M3", "t0": 70.0, "t1": 74.0, "selected_plan": %1$s, "plan_observation": %2$s}
                 ],
                 "coaching_outcomes": [
                   {"message_id": "M3", "selected_plan": %1$s, "plan_observation": %2$s, "t0": 70.0, "t1": 74.0},
                   {"message_id": "M3", "selected_plan": %1$s, "plan_observation": %2$s, "t0": 75.0, "t1": 78.0}
                 ]}
                """.formatted(PAUSE_PLAN, OBSERVED);
        ReportScenes scenes = view(report).scenes();

        // 문장 행은 둘 다 남기되, 고른 목표와 관측은 그 메시지에서 가장 앞 문장에만
        assertThat(scenes.emphasis()).extracting(Emphasis::t0, row -> row.selectedPlan() != null,
                        row -> row.planObservation() != null)
                .containsExactly(tuple(75.0, false, false), tuple(70.0, true, true));
        assertThat(scenes.coachingOutcomes()).extracting(CoachingOutcome::messageId, CoachingOutcome::t0)
                .containsExactly(tuple("M3", 70.0));
    }

    @Test
    void 불완전한_결과_행은_빼고_같은_메시지의_정상_행을_남김() { // #343 지원 님 — 불완전한 행 → 정상 행 순서
        String report = """
                {"coaching_outcomes": [
                   {"message_id": "M1"},
                   {"message_id": "M1", "selected_plan": %1$s, "plan_observation": %2$s, "t0": 70.0, "t1": 74.0},
                   {"selected_plan": %1$s, "plan_observation": %2$s},
                   {"message_id": "M2", "selected_plan": %1$s, "plan_observation": "깨진 값"},
                   {"message_id": "M3", "selected_plan": %1$s,
                    "plan_observation": {"status": "UNAVAILABLE", "value": null, "unit": null, "reason": "정렬 실패"},
                    "t0": null, "t1": null}
                 ]}
                """.formatted(PAUSE_PLAN, OBSERVED);

        List<CoachingOutcome> outcomes = view(report).scenes().coachingOutcomes();

        // 메시지 ID·고른 목표·관측이 다 있는 행만 (#343 인서 님 — 화면 타입에 null이 없음). 정렬 실패 행은 시각만 null로 남김
        assertThat(outcomes).extracting(CoachingOutcome::messageId, CoachingOutcome::t0)
                .containsExactly(tuple("M1", 70.0), tuple("M3", null));
        assertThat(outcomes.getFirst().planObservation().status()).isEqualTo("OBSERVED");
        assertThat(outcomes.get(1).planObservation().reason()).isEqualTo("정렬 실패");
    }

    @Test
    void 같은_메시지의_두_행이_시작_시각이_같거나_없으면_앞_행에만_목표를_실음() { // #343 인서 님
        String report = """
                {"emphasis": [
                   {"message_id": "M3", "t0": 70.0, "selected_plan": %1$s, "plan_observation": %2$s},
                   {"message_id": "M3", "t0": 70.0, "selected_plan": %1$s, "plan_observation": %2$s},
                   {"message_id": "M4", "selected_plan": %1$s, "plan_observation": %2$s},
                   {"message_id": "M4", "selected_plan": %1$s, "plan_observation": %2$s}
                 ]}
                """.formatted(PAUSE_PLAN, OBSERVED);

        assertThat(view(report).scenes().emphasis()).extracting(Emphasis::messageId, row -> row.selectedPlan() != null)
                .containsExactly(tuple("M3", true), tuple("M3", false), tuple("M4", true), tuple("M4", false));
    }

    @Test
    void 구성_항목에만_확인_항목을_싣고_P1의_0초도_그대로() {
        ReportView view = view(REPORT_1_9);
        Item structure = item(view, "structure");

        assertThat(item(view, "speech_rate").checks()).isNull();
        assertThat(structure.checks()).extracting(Check::id, Check::label, Check::pass, Check::delivered, Check::total)
                .containsExactly(tuple("S1", "메시지 전달", true, 2, 3),
                        tuple("P1", "청중에게 묻기", true, null, null),
                        tuple("P2", "반응 받아 이어 가기", null, null, null)); // P2 pass=null은 판단 보류
        Check p1 = structure.checks().get(1);
        assertThat(p1.quote()).isEqualTo("여러분은 어떻게 하시나요?");
        assertThat(p1.waitAfterSec().isNumber()).isTrue();
        assertThat(p1.waitAfterSec().asDouble()).isEqualTo(0.0); // 바로 이어 말한 0초를 null로 바꾸지 않음
        assertThat(structure.checks().get(2).rejected()).isEqualTo("혼자 찍은 연습");
    }

    @Test
    void 응답_JSON에서_쉼_칸은_P1에만_있고_못_잰_값은_null() throws Exception {
        String report = """
                {"items": {"structure": {"label": "구성·메시지", "score": 4.0, "checks": [
                  {"id": "P1", "label": "청중에게 묻기", "pass": true, "quote": "q", "rejected": "", "wait_after_sec": 2.4},
                  {"id": "P1b", "label": "청중에게 묻기", "pass": true, "quote": "q", "rejected": "", "wait_after_sec": null},
                  {"id": "R1", "label": "요청", "pass": false, "quote": "", "rejected": ""}
                ]}}}
                """;
        JsonNode checks = jsonMapper.readTree(jsonMapper.writeValueAsString(item(view(report), "structure")))
                .path("checks");

        assertThat(checks.get(0).path("waitAfterSec").asDouble()).isEqualTo(2.4);
        assertThat(checks.get(1).has("waitAfterSec")).isTrue();
        assertThat(checks.get(1).path("waitAfterSec").isNull()).isTrue();  // 못 잼 → null
        assertThat(checks.get(2).has("waitAfterSec")).isFalse();           // P1이 아님 → 칸 없음
    }

    @Test
    void 확인_항목의_글자_칸이_없으면_빈_글자() { // C5: label·quote·rejected는 string
        String report = """
                {"items": {"structure": {"label": "구성·메시지", "checks": [{"id": "S2", "pass": false}]}}}
                """;
        Check check = item(view(report), "structure").checks().getFirst();

        assertThat(check).extracting(Check::label, Check::quote, Check::rejected, Check::pass, Check::waitAfterSec)
                .containsExactly("", "", "", false, null);
    }

    @Test
    void 리포트_1_8은_새_칸이_null이고_단서_수는_cues로_다시_셈() {
        ReportView view = view(REPORT_1_8);
        ReportScenes scenes = view.scenes();
        Emphasis row = scenes.emphasis().getFirst();

        assertThat(scenes.cards()).isEmpty();
        assertThat(scenes.coachingOutcomes()).isEmpty();
        assertThat(scenes.captureCheck().badge()).isEqualTo("확인 필요");
        assertThat(row.messageId()).isEqualTo("m1");
        assertThat(row.messageText()).isNull();
        assertThat(row.selectedPlan()).isNull();
        assertThat(row.planObservation()).isNull();
        assertThat(row.rateRatio()).isNull();
        assertThat(row.pauseBefore()).isNull();
        assertThat(row.labels()).isEmpty();
        assertThat(row.cues()).isEqualTo(new ReportScenes.Cues(true, false, null, false));
        assertThat(row.cuesExpected()).isEqualTo(4);
        assertThat(row.cuesMeasurable()).isEqualTo(3);
        assertThat(row.cuesObserved()).isEqualTo(1);
        assertThat(item(view, "structure").checks()).isNull(); // checks 칸이 없는 옛 구성 항목
    }

    @Test
    void cues도_없는_장면_행은_단서_수를_만들지_않음() {
        String report = """
                {"emphasis": [{"message_id": "m1", "t0": 1.0, "t1": 2.0, "observed": "…"}]}
                """;
        Emphasis row = view(report).scenes().emphasis().getFirst();

        assertThat(row.cues()).isEqualTo(new ReportScenes.Cues(null, null, null, null));
        assertThat(row.cuesExpected()).isNull();
        assertThat(row.cuesMeasurable()).isNull();
        assertThat(row.cuesObserved()).isNull();
        assertThat(row.fillersBefore()).isZero();
        assertThat(view(report).scenes().cards()).isEmpty();
        assertThat(view(report).scenes().captureCheck()).isNull();
        assertThat(view(report).scenes().resolved()).isEmpty();
    }

    @Test
    void 장면_칸이_없는_옛_리포트는_scenes가_null() {
        ReportView view = view(REPORT_OLD);

        assertThat(view.scenes()).isNull();
        assertThat(view.context()).isEmpty();
        assertThat(item(view, "speech_rate").checks()).isNull();
    }

    private ReportView view(String reportJson) {
        Proposal proposal = Proposal.builder().title("신사업 제안").build();
        Attempt attempt = Attempt.imported(proposal, 1, "engine-1", "1.2", 4.1, 303.5,
                LocalDateTime.of(2026, 12, 3, 14, 7), reportJson);
        return assembler.assemble(attempt, "신사업 제안", 15, 12L, List.of());
    }

    private Item item(ReportView view, String key) {
        return view.items().stream().filter(each -> each.key().equals(key)).findFirst().orElseThrow();
    }
}
