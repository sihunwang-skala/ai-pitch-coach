package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportView;
import com.captainq.coach.attempt.dto.ReportView.Card;
import com.captainq.coach.attempt.dto.ReportView.Item;
import com.captainq.coach.proposal.Proposal;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

class ReportAssemblerTest {

    private static final String REPORT = """
            {
              "schemaVersion": "1.1", "status": "DONE", "total": 4.1, "rubric_version": "0.6",
              "metrics": {
                "spm": {"value": 313.4, "label": "평균 발화 속도", "text": "313음절/분"},
                "gaze_front_ratio": {"value": 0.68, "label": "정면 시선", "text": "68%"},
                "hesitation_per_min": {"value": 1.4, "label": "긴 멈춤", "text": "1.4회/분"},
                "filler_count": 14
              },
              "items": {
                "speech_rate": {"label": "발화 속도", "score": 4.7,
                  "evidence": ["평균 발화 속도 313음절/분 (기준 270~350) → 5.0점"],
                  "focus": {"metric": "spm", "label": "말 속도", "value_text": "313음절/분", "target": "270~350", "score": 5.0}},
                "structure": {"label": "구성·메시지", "score": null, "in_total": false, "evidence": []}
              },
              "findings": [
                {"item": "confidence", "type": "improve", "code": "GAZE_AWAY", "start": 20.0, "end": 30.0, "text": "아래쪽을 8초 봤어요", "slide": 2, "tip": "청중 쪽을 봐 주세요"},
                {"item": "speech_rate", "type": "improve", "code": "FAST_SPEECH", "start": 10.0, "end": 20.0, "text": "말이 빨라요"},
                {"item": "speech_rate", "type": "improve", "start": 40.0, "end": 50.0, "text": "말이 빨라요"},
                {"item": "speech_rate", "type": "good", "start": 60.0, "end": 70.0, "text": "속도가 고르게 유지됐어요"}
              ],
              "messages": {"checks": [{"pass": true}, {"pass": false}, {"pass": false}]}
            }
            """;

    private final ReportAssembler assembler = new ReportAssembler(JsonMapper.builder().build());

    @Test
    void 헤더에_제한_시간과_다시_보기_영상을_실음() { // 발표 시간 vs 제한 카드, 영상 다시 보기
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.header().presentationMinutes()).isEqualTo(15);
        assertThat(view.header().videoId()).isEqualTo(12L);
        assertThat(view.header().overSec()).isNull();          // 옛 리포트엔 time·score_hold 칸이 없음
        assertThat(view.header().scoreHoldMessage()).isNull();
    }

    @Test
    void 헤더에_엔진의_초과_시간과_총점_보류_문구를_실음() { // 리포트 종합 평가 (#305 은주 님)
        String report = """
                {"status": "DONE", "time": {"limit_sec": 900, "over_sec": 42.5},
                 "score_hold": {"reason": "short_speech", "speech_sec": 12, "min_sec": 30,
                                "message": "평가할 발표 발화가 부족해요"}}
                """;
        ReportView view = assembler.assemble(attempt(report), "신사업 제안", 15, 12L, List.of());

        assertThat(view.header().overSec()).isEqualTo(42.5);
        assertThat(view.header().scoreHoldMessage()).isEqualTo("평가할 발표 발화가 부족해요");
    }

    @Test
    void 헤더는_회차에_저장해_둔_값으로_채움() {
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.header().attemptNo()).isEqualTo(3);
        assertThat(view.header().proposalTitle()).isEqualTo("신사업 제안");
        assertThat(view.header().totalScore()).isEqualTo(4.1);
        assertThat(view.header().durationSec()).isEqualTo(303.5);
        assertThat(view.header().rehearsedAt()).isEqualTo(LocalDateTime.of(2026, 11, 9, 14, 7));
    }

    @Test
    void 구간별_피드백은_시작_시각_순이고_없는_칸은_null() {
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.alerts()).extracting("code", "startSec", "slide", "tip")
                .containsExactly(
                        tuple("FAST_SPEECH", 10.0, null, null),
                        tuple("GAZE_AWAY", 20.0, 2, "청중 쪽을 봐 주세요"),
                        tuple(null, 40.0, null, null),
                        tuple(null, 60.0, null, null));
    }

    @Test
    void 지표_카드는_정해진_순서로_5개() {
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.cards()).extracting(Card::key, Card::valueText, Card::value)
                .containsExactly(
                        tuple("speechRate", "313음절/분", 313.4),
                        tuple("gaze", "68%", 0.68),
                        tuple("midPause", "1.4회/분", 1.4),
                        tuple("filler", "14회", 14.0),
                        tuple("missing", "2곳", 2.0));
    }

    @Test
    void 항목_점수에_고칠_구간_수와_가장_고칠_지표가_붙음() {
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.items()).extracting(Item::key, Item::label, Item::score, Item::inTotal, Item::improveCount)
                .containsExactly(
                        tuple("speech_rate", "발화 속도", 4.7, true, 2),     // good은 세지 않음
                        tuple("structure", "구성·메시지", null, false, 0));  // 측정 못 한 점수는 null, 총점 제외
        assertThat(view.items().get(0).focus().valueText()).isEqualTo("313음절/분");
        assertThat(view.items().get(1).focus()).isNull();
        assertThat(view.items().get(0).evidence()).hasSize(1);
    }

    @Test
    void 항목_순서는_DB를_거쳐도_고정됨() {
        // jsonb에 저장했다 꺼내면 키가 길이 순으로 바뀜 (delivery → structure → confidence → speech_rate → tone_manner)
        ReportView view = assembler.assemble(attempt("""
                {"items": {
                  "delivery": {"label": "전달력"}, "structure": {"label": "구성·메시지"},
                  "confidence": {"label": "시선·안정감"}, "new_item": {"label": "새 항목"},
                  "speech_rate": {"label": "발화 속도"}, "tone_manner": {"label": "톤앤매너"}}}
                """), "신사업 제안", 15, 12L, List.of());

        assertThat(view.items()).extracting(Item::key)
                .containsExactly("speech_rate", "delivery", "confidence", "tone_manner", "structure", "new_item");
    }

    @Test
    void pass가_없는_메시지도_누락으로_셈() { // 회차 비교와 같은 규칙
        ReportView view = assembler.assemble(attempt("""
                {"messages": {"checks": [{"pass": true}, {"id": "M2"}]}}
                """), "신사업 제안", 15, 12L, List.of());

        assertThat(view.cards()).extracting(Card::key, Card::valueText).contains(tuple("missing", "1곳"));
    }

    @Test
    void 지표가_없는_옛_리포트는_값이_null이고_군말은_사건_개수로_셈() {
        ReportView view = assembler.assemble(attempt("""
                {"total": 3.8, "events": {"fillers": [{"t": 1.0}, {"t": 2.0}]}}
                """), "신사업 제안", 15, 12L, List.of());

        assertThat(view.cards()).extracting(Card::key, Card::valueText)
                .contains(tuple("speechRate", null), tuple("filler", "2회"), tuple("missing", null));
        assertThat(view.items()).isEmpty();
        assertThat(view.alerts()).isEmpty();
    }

    // ── 총점에 들어간 항목 ──

    @Test
    void 총점_항목은_엔진이_준_total_items를_그대로_씀() { // 엔진 1.3부터
        String report = """
                {"schemaVersion": "1.3", "total_items": ["speech_rate", "delivery"], "items": {}}
                """;

        assertThat(assembler.totalItems(attempt(report))).containsExactly("speech_rate", "delivery");
    }

    @Test
    void 총점_항목이_없는_옛_리포트는_점수가_있고_총점에_넣는_항목으로_계산() {
        // delivery를 앞에 둠 — jsonb는 키 순서를 보존하지 않으니 ITEM_ORDER 순서로 나와야 함
        String report = """
                {"schemaVersion": "1.2", "items": {
                  "delivery": {"score": 4.8},
                  "speech_rate": {"score": 1.5, "in_total": true},
                  "confidence": {"score": null},
                  "structure": {"score": 1.0, "in_total": false}
                }}
                """;

        assertThat(assembler.totalItems(attempt(report))).containsExactly("speech_rate", "delivery");
    }

    @Test
    void 리포트가_없는_회차는_총점_항목도_빈_목록() { // 업로드 중·분석 중·실패
        Attempt uploading = Attempt.uploaded(Proposal.builder().title("신사업 제안").build(), 4);

        assertThat(assembler.totalItems(uploading)).isEmpty();
    }

    // ── 범위 밖 지표 (요약 카드). 지표 점수 5점 = 기준 안, 5점 미만 = 기준 밖 ──

    private static final String RANGE_REPORT = """
            {
              "schemaVersion": "1.3",
              "items": {
                "confidence": {"label": "시선·안정감", "score": 4.0, "parts": [
                  {"metric": "gaze_front_ratio", "label": "정면 시선", "value_text": "68%", "target": "80% 이상이면 만점", "score": 3.5},
                  {"metric": "hesitation_per_min", "label": "문장 중간 긴 멈춤", "value_text": "0.0회/분", "target": "한 번도 없으면 만점", "score": 5.0},
                  {"metric": "posture_sway", "label": "몸 흔들림", "value_text": "측정 불가", "target": "어깨너비의 약 6% 이하면 만점", "score": null}
                ]},
                "speech_rate": {"label": "발화 속도", "score": 4.2, "parts": [
                  {"metric": "spm", "label": "평균 발화 속도", "value_text": "313음절/분", "target": "기준 260음절/분~350음절/분", "score": 5.0},
                  {"metric": "fast_ratio", "label": "빠른 구간 비율", "value_text": "30%", "target": "10% 이하면 만점", "score": 3.0}
                ]},
                "structure": {"label": "구성·메시지", "score": 2.0, "in_total": false, "parts": [
                  {"metric": "structure_rate", "label": "구성 체크 통과", "value_text": "40%", "target": "모두 통과하면 만점", "score": 2.0}
                ]},
                "delivery": {"label": "전달력", "score": null, "parts": [
                  {"metric": "filler_per_min", "label": "군말", "value_text": "3.0회/분", "target": "0.5회/분 이하면 만점", "score": 2.5}
                ]}
              }
            }
            """;

    @Test
    void 범위_점수가_5점_미만인_지표만_기준_밖이고_낮은_점수부터() {
        ReportView view = assembler.assemble(attempt(RANGE_REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.metricRange().outside())
                .extracting("metric", "item", "valueText", "score")
                .containsExactly(
                        tuple("fast_ratio", "speech_rate", "30%", 3.0),
                        tuple("gaze_front_ratio", "confidence", "68%", 3.5));
    }

    @Test
    void 범위_총점에_안_들어가는_항목과_측정_불가_항목과_못_잰_지표는_세지_않음() {
        // 셈: spm·fast_ratio(발화 속도) + gaze·hesitation(시선·안정감) = 4개
        // 안 셈: posture_sway(못 잰 지표), structure_rate(총점 제외 항목), filler_per_min(항목 점수가 null)
        ReportView view = assembler.assemble(attempt(RANGE_REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.metricRange().measuredCount()).isEqualTo(4);
        assertThat(view.metricRange().outside()).extracting("metric")
                .doesNotContain("structure_rate", "filler_per_min");
    }

    @Test
    void 범위_전달_지표_표는_잰_지표_전부를_항목_순서대로_범위_안밖과_함께() {
        // RANGE_REPORT는 시선·안정감이 발화 속도보다 먼저 적혀 있음 (jsonb를 거치면 순서가 바뀌는 것과 같은 상황)
        // → 표는 ITEM_ORDER(발화 속도 → … → 시선·안정감)대로, 한 항목 안은 엔진 parts 순서대로. 못 잰 지표(몸 흔들림)는 없음
        ReportView view = assembler.assemble(attempt(RANGE_REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.metricRange().metrics())
                .extracting("metric", "item", "inRange")
                .containsExactly(
                        tuple("spm", "speech_rate", true),
                        tuple("fast_ratio", "speech_rate", false),
                        tuple("gaze_front_ratio", "confidence", false),
                        tuple("hesitation_per_min", "confidence", true));
    }

    @Test
    void 범위_parts가_없는_옛_리포트는_잰_지표_0개() { // 화면은 "측정 불가"
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.metricRange().measuredCount()).isZero();
        assertThat(view.metricRange().outside()).isEmpty();
        assertThat(view.metricRange().metrics()).isEmpty();
    }

    // ── 항목 카드 (피그마 v5 항목별 점수와 근거): 잰 지표 줄 · AI 코치 한마디 ──

    @Test
    void 항목마다_잰_지표와_코치_한마디를_싣고_시험_중_항목도_지표를_보여_줌() {
        String report = """
                {"items": {
                  "speech_rate": {"label": "발화 속도", "score": 3.9,
                    "comment": "7장 이후 빨라졌어요.", "tip": "숫자 앞에서 한 박자 쉬어 보세요.",
                    "parts": [
                      {"metric": "spm", "label": "말 빠르기", "value_text": "328음절/분", "target": "기준 260~300", "score": 3.5},
                      {"metric": "fast_ratio", "label": "속도 변화", "value_text": "12%", "target": "20% 이하면 만점", "score": 5.0},
                      {"metric": "pause", "label": "못 잰 지표", "value_text": null, "target": "…", "score": null}]},
                  "structure": {"label": "구성·메시지", "score": 3.0, "in_total": false,
                    "parts": [{"metric": "structure_rate", "label": "구성 체크", "value_text": "3 / 5", "target": "모두 통과하면 만점", "score": 3.0}]}
                }}
                """;

        ReportView view = assembler.assemble(attempt(report), "신사업 제안", 15, 12L, List.of());

        Item speechRate = view.items().get(0);
        assertThat(speechRate.metrics()).extracting("label", "valueText", "inRange")
                .containsExactly(tuple("말 빠르기", "328음절/분", false), tuple("속도 변화", "12%", true)); // 못 잰 지표는 뺌
        assertThat(speechRate.unmeasured()).containsExactly("못 잰 지표"); // 대신 이름만 따로 → 카드 "일부만 측정"
        assertThat(speechRate.comment()).isEqualTo("7장 이후 빨라졌어요.");
        assertThat(speechRate.tip()).isEqualTo("숫자 앞에서 한 박자 쉬어 보세요.");
        // 전달 지표 표(metricRange)는 총점 제외 항목을 세지 않지만, 항목 카드는 시험 중이어도 잰 값을 보여 줌
        assertThat(view.items().get(1).metrics()).extracting("label").containsExactly("구성 체크");
    }

    @Test
    void 코치_한마디가_없는_리포트는_null이고_지표가_없으면_빈_목록() { // LLM이 꺼져 있었거나 옛 리포트
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.items().get(0).comment()).isNull();
        assertThat(view.items().get(0).tip()).isNull();
        assertThat(view.items().get(0).metrics()).isEmpty();
        assertThat(view.items().get(0).unmeasured()).isEmpty();
    }

    @Test
    void 근거_카드_셋을_같이_실음() { // 자세한 규칙은 ReportEvidenceReaderTest
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.evidence().messages().total()).isEqualTo(3);
        assertThat(view.evidence().messages().missed()).hasSize(2);
        assertThat(view.evidence().numbers()).isNull(); // REPORT에는 crosscheck가 없음
    }

    // ── 점수 영역 (피그마 v5): 100점 · 몇 개 항목 · 회차별 종합 점수 ──

    @Test
    void 점수_형식_14는_엔진이_준_항목_수와_항목_100점을_씀() {
        String report = """
                {"schemaVersion": "1.4", "total_basis": {"used": 3, "of": 4},
                 "items": {"speech_rate": {"label": "발화 속도", "score": 3.9, "score_100": 72}}}
                """;

        ReportView view = assembler.assemble(attempt(report), "신사업 제안", 15, 12L, List.of());

        assertThat(view.score().total100()).isEqualTo(78); // 회차 총점 4.1 → (4.1−1)÷4×100 = 77.5 → 78
        assertThat(view.score().basisUsed()).isEqualTo(3);
        assertThat(view.score().basisOf()).isEqualTo(4);
        assertThat(view.items()).extracting(Item::score100).containsExactly(72);
    }

    @Test
    void 점수_옛_리포트는_항목_100점을_같은_식으로_계산하고_넣을_수_있는_항목_수는_null() {
        ReportView view = assembler.assemble(attempt(REPORT), "신사업 제안", 15, 12L, List.of());

        assertThat(view.score().basisUsed()).isEqualTo(1); // 점수가 있고 총점에 넣는 항목 = 발화 속도 하나
        assertThat(view.score().basisOf()).isNull();
        assertThat(view.items()).extracting(Item::key, Item::score100)
                .containsExactly(tuple("speech_rate", 93), tuple("structure", null)); // 4.7 → 92.5 → 93, 측정 불가는 null
    }

    @Test
    void 점수_100점_환산은_1점이_0점_5점이_100점() {
        assertThat(ReportAssembler.toHundred(1.0)).isZero();
        assertThat(ReportAssembler.toHundred(5.0)).isEqualTo(100);
        assertThat(ReportAssembler.toHundred(3.0)).isEqualTo(50);
        assertThat(ReportAssembler.toHundred(4.1)).isEqualTo(78); // 77.5 — 컴퓨터 소수 오차로 77이 되면 안 됨
        assertThat(ReportAssembler.toHundred(null)).isNull();
    }

    // ── 회차별 종합 점수에 넣을 회차 (scoreHistory) ──

    private static final String TWO_ITEMS = """
            {"total_items": ["speech_rate", "delivery"]}
            """;
    private static final String FOUR_ITEMS = """
            {"total_items": ["speech_rate", "delivery", "confidence", "tone_manner"]}
            """;

    private Attempt done(int attemptNo, String rubricVersion, double totalScore, String reportJson) {
        return Attempt.imported(Proposal.builder().title("신사업 제안").build(), attemptNo, "engine-" + attemptNo,
                rubricVersion, totalScore, 300.0, LocalDateTime.of(2026, 11, 20 + attemptNo, 10, 0), reportJson);
    }

    @Test
    void 회차별_점수_끝난_회차만_지금_회차까지_회차_순으로() {
        Attempt first = done(1, "0.9", 3.8, FOUR_ITEMS);
        Attempt second = done(2, "0.9", 4.0, FOUR_ITEMS);
        Attempt third = done(3, "0.9", 4.1, FOUR_ITEMS);
        Attempt fourth = done(4, "0.9", 4.5, FOUR_ITEMS); // 지금(3회차)보다 뒤
        Attempt analyzing = Attempt.uploaded(Proposal.builder().title("신사업 제안").build(), 5);

        List<Attempt> history = assembler.scoreHistory(third, List.of(analyzing, fourth, third, first, second));

        assertThat(history).extracting(Attempt::getAttemptNo).containsExactly(1, 2, 3);
    }

    @Test
    void 회차별_점수_기준표_버전이_다르면_뺌() { // #95처럼 기준이 바뀐 뒤 첫 회차부터 다시 쌓임
        Attempt old = done(1, "0.8", 3.8, FOUR_ITEMS);
        Attempt current = done(2, "0.9", 4.0, FOUR_ITEMS);

        assertThat(assembler.scoreHistory(current, List.of(old, current)))
                .extracting(Attempt::getAttemptNo).containsExactly(2);
    }

    @Test
    void 회차별_점수_총점에_들어간_항목이_다르면_뺌() { // 영상만 올린 회차(2개 항목 평균)는 잇지 않음
        Attempt uploadOnly = done(1, "0.9", 4.6, TWO_ITEMS);
        Attempt current = done(2, "0.9", 4.0, FOUR_ITEMS);

        assertThat(assembler.scoreHistory(current, List.of(uploadOnly, current)))
                .extracting(Attempt::getAttemptNo).containsExactly(2);
    }

    @Test
    void 회차별_점수_응답에는_회차마다_100점이_실림() {
        Attempt first = done(1, "0.9", 3.8, FOUR_ITEMS);
        Attempt current = done(2, "0.9", 4.1, FOUR_ITEMS);

        ReportView view = assembler.assemble(current, "신사업 제안", 15, 12L, List.of(first, current));

        assertThat(view.score().history()).extracting("attemptNo", "total100")
                .containsExactly(tuple(1, 70), tuple(2, 78)); // 3.8 → 70, 4.1 → 77.5 → 78
    }

    private Attempt attempt(String reportJson) {
        Proposal proposal = Proposal.builder().title("신사업 제안").build();
        return Attempt.imported(proposal, 3, "engine-1", "0.6", 4.1, 303.5,
                LocalDateTime.of(2026, 11, 9, 14, 7), reportJson);
    }
}
