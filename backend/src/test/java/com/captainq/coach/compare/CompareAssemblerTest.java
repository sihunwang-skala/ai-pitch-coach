package com.captainq.coach.compare;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.compare.dto.CompareView;
import com.captainq.coach.compare.dto.CompareView.CompareMetric;
import com.captainq.coach.compare.dto.CompareView.CompareQa;
import com.captainq.coach.compare.dto.CompareView.CompareRound;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

class CompareAssemblerTest {

    private final CompareAssembler assembler = new CompareAssembler(JsonMapper.builder().build());

    @Test
    void 회차가_없으면_빈_화면() {
        CompareView view = assembler.assemble(List.of());

        assertThat(view.attempts()).isEmpty();
        assertThat(view.metrics()).isEmpty();
        assertThat(view.coachingPoints()).isEmpty();
    }

    @Test
    void 첫_회차와_마지막_회차를_비교함() {
        Attempt first = attempt(1, 3.3, report(362.4, 2.0, 0.553, 21, 4, List.of("1회차 목표")));
        Attempt last = attempt(2, 3.9, report(328.1, 3.5, 0.681, 14, 2, List.of("메시지 3 전달하기", "군말 줄이기")));

        CompareView view = assembler.assemble(List.of(first, last));

        assertThat(view.attempts()).extracting("attemptNo", "score")
                .containsExactly(tuple(1, 58.0), tuple(2, 73.0)); // 100점 (3.3 → 58, 3.9 → 73)
        assertMetric(view, "SPEED", List.of("362", "328"), "−34", BadgeLevel.GOOD); // 느려졌지만 속도 점수가 올라서 GOOD
        assertMetric(view, "GAZE", List.of("55%", "68%"), "+13%p", BadgeLevel.GOOD);
        assertMetric(view, "FILLER", List.of("21회", "14회"), "−7", BadgeLevel.GOOD);
        assertMetric(view, "OMISSION", List.of("4곳", "2곳"), "−2", BadgeLevel.GOOD);
        assertMetric(view, "SCORE", List.of("58점", "73점"), "+15점", BadgeLevel.GOOD);
        assertThat(view.coachingPoints()).containsExactly("메시지 3 전달하기", "군말 줄이기"); // 마지막 회차 것만
    }

    @Test
    void 다른_채점_버전은_점수만_표시하고_차이는_내지_않음() {
        Attempt first = attempt(1, 3.3, null, "1.0");
        Attempt last = attempt(2, 3.9, null, "1.1+msg");

        CompareView view = assembler.assemble(List.of(first, last));

        assertThat(view.rounds()).extracting("rubricVersion").containsExactly("1.0", "1.1+msg");
        assertMetric(view, "SCORE", List.of("58점", "73점"), null, null); // 100점(#246)
    }

    @Test
    void 총점_항목이_다르면_같은_버전이어도_총점_차이를_내지_않음() {
        Attempt first = attempt(1, 3.3, "{\"total_items\":[\"speech_rate\"]}");
        Attempt last = attempt(2, 3.9, "{\"total_items\":[\"speech_rate\",\"delivery\"]}");

        CompareView view = assembler.assemble(List.of(first, last));

        assertThat(view.rounds().getLast().totalItems()).containsExactly("speech_rate", "delivery");
        assertMetric(view, "SCORE", List.of("58점", "73점"), null, null); // 100점(#246)
    }

    @Test
    void 나빠지면_BAD_그대로면_판단하지_않음() {
        Attempt first = attempt(1, 3.9, report(330.0, 3.0, 0.70, 10, 1, List.of()));
        Attempt last = attempt(2, 3.5, report(330.0, 3.0, 0.60, 15, 1, List.of()));

        CompareView view = assembler.assemble(List.of(first, last));

        assertMetric(view, "SPEED", List.of("330", "330"), "0", null);
        assertMetric(view, "GAZE", List.of("70%", "60%"), "−10%p", BadgeLevel.BAD);
        assertMetric(view, "FILLER", List.of("10회", "15회"), "+5", BadgeLevel.BAD);
        assertMetric(view, "OMISSION", List.of("1곳", "1곳"), "0", null);
        assertMetric(view, "SCORE", List.of("73점", "63점"), "−10점", BadgeLevel.BAD);
    }

    @Test
    void 회차가_하나면_변화를_내지_않음() {
        Attempt only = attempt(1, 3.3, report(362.0, 2.0, 0.55, 21, 4, List.of()));

        CompareView view = assembler.assemble(List.of(only));

        assertMetric(view, "GAZE", List.of("55%"), null, null);
        assertMetric(view, "SCORE", List.of("58점"), null, null);
    }

    @Test
    void 리포트에_값이_없거나_깨져_있으면_자리표시() {
        Attempt broken = attempt(1, 3.0, "{깨진 json");
        Attempt noMessages = attempt(2, 3.4, "{\"metrics\":{\"spm\":{\"value\":300}},\"messages\":null}");

        CompareView view = assembler.assemble(List.of(broken, noMessages));

        assertMetric(view, "SPEED", List.of("-", "300"), null, null);
        assertMetric(view, "OMISSION", List.of("-", "-"), null, null);
        // 깨진 리포트는 총점 항목을 알 수 없어 차이를 내지 않음 (지원 님 #280), 점수는 100점 (#246)
        assertMetric(view, "SCORE", List.of("50점", "60점"), null, null);
        assertThat(view.coachingPoints()).isEmpty();
    }

    @Test
    void 회차_날짜는_연습한_시각으로_나감() {
        LocalDateTime rehearsedAt = LocalDateTime.of(2026, 11, 9, 14, 50, 10);
        Attempt attempt = importedAttempt(1, rehearsedAt);

        CompareView view = assembler.assemble(List.of(attempt));

        assertThat(view.attempts()).extracting("date").containsExactly(rehearsedAt);
    }

    @Test
    void 연습_시각이_없으면_저장된_시각으로_대신함() {
        LocalDateTime createdAt = LocalDateTime.of(2026, 11, 12, 9, 0, 0);
        Attempt attempt = importedAttempt(1, null);
        // createdAt은 DB에 저장할 때 채워지는 칸이라, 테스트에서는 직접 넣어 줌
        ReflectionTestUtils.setField(attempt, "createdAt", createdAt);

        CompareView view = assembler.assemble(List.of(attempt));

        assertThat(view.attempts()).extracting("date").containsExactly(createdAt);
    }

    @Test
    void v4_회차마다_발표_숫자와_목표를_줌() {
        Attempt first = attempt(1, 3.76, V4_REPORT);

        CompareView view = assembler.assemble(List.of(first), Map.of(), 15);

        CompareRound round = view.rounds().getFirst();
        assertThat(round.attemptNo()).isEqualTo(1);
        assertThat(round.total100()).isEqualTo(69); // (3.76 − 1) ÷ 4 × 100
        // 순서는 발표 리포트와 같게, score_100이 없으면 5점 점수로 계산
        assertThat(round.items()).extracting("key", "label", "score100")
                .containsExactly(tuple("delivery", "전달력", 66), tuple("structure", "구성", 75));
        assertThat(round.fillerCount()).isEqualTo(4);
        assertThat(round.fillerInRange()).isFalse();
        assertThat(round.fillerWords()).extracting("word", "count")
                .containsExactly(tuple("어", 2), tuple("음", 1), tuple("그러니까", 1));
        assertThat(round.gazeRatio()).isEqualTo(0.55);
        assertThat(round.keywords()).extracting("text", "delivered")
                .containsExactly(tuple("TCO 30% 절감", true), tuple("무중단 전환", false));
        assertThat(round.qa()).isNull(); // 이 회차로 한 질의응답이 없음

        assertThat(view.targets().presentationMinutes()).isEqualTo(15);
        assertThat(view.targets().gazeRatio()).isEqualTo(0.6);
        assertThat(view.targets().followupHandledRatio()).isEqualTo(0.7);
    }

    @Test
    void v4_질의응답_숫자는_그_회차_발표의_리포트에서() {
        Attempt first = attempt(1, 3.5, "{}");
        Attempt second = attempt(2, 3.8, "{}");
        ReflectionTestUtils.setField(first, "id", 11L);
        ReflectionTestUtils.setField(second, "id", 12L);

        CompareView view = assembler.assemble(List.of(first, second), Map.of(12L, QA_REPORT), null);

        assertThat(view.rounds().get(0).qa()).isNull();
        CompareQa qa = view.rounds().get(1).qa();
        assertThat(qa.questionCount()).isEqualTo(4); // 물은 질문 수 (summary.answers 3은 답이 있는 줄만 센 값이라 안 씀)
        assertThat(qa.followupReceived()).isEqualTo(2);
        assertThat(qa.followupHandled()).isEqualTo(1); // 꼬리질문 중 "맞음"만 (부분 맞음은 아님)
        assertThat(qa.unanswered()).isEqualTo(1); // 시간이 없어 묻지 못한 질문은 뺌
        // 빈 리포트면 칸은 null, 목록은 비어 있음
        CompareRound empty = view.rounds().get(0);
        assertThat(empty.total100()).isEqualTo(63);
        assertThat(empty.items()).isEmpty();
        assertThat(empty.fillerWords()).isEmpty();
        assertThat(empty.fillerCount()).isNull();
        assertThat(empty.keywords()).isNull();
        assertThat(view.targets().presentationMinutes()).isNull();
    }

    @Test
    void v4_질의응답_리포트가_깨져_있으면_그_회차만_질의응답_없이() {
        Attempt only = attempt(1, 3.5, "{}");
        ReflectionTestUtils.setField(only, "id", 21L);

        CompareView view = assembler.assemble(List.of(only), Map.of(21L, "{깨진"), null);

        assertThat(view.rounds().getFirst().qa()).isNull();
    }

    @Test
    void v4_회차가_없어도_목표는_줌() {
        CompareView view = assembler.assemble(List.of(), Map.of(), 20);

        assertThat(view.rounds()).isEmpty();
        assertThat(view.targets().presentationMinutes()).isEqualTo(20);
    }

    // v4가 읽는 칸만. jsonb처럼 항목 순서를 뒤집어 둠 (structure가 먼저)
    private static final String V4_REPORT = """
            {
              "items": {
                "structure": {"label": "구성", "score": 4.0},
                "delivery": {"label": "전달력", "score": 3.6, "score_100": 66,
                             "parts": [{"metric": "filler_per_min", "score": 3.2}]}
              },
              "metrics": {"gaze_front_ratio": {"value": 0.55}, "filler_count": {"value": 4}},
              "events": {"fillers": [
                {"t": 1.0, "word": "어"}, {"t": 2.0, "word": "음"}, {"t": 3.0, "word": "어"}, {"t": 4.0, "word": "그러니까"}
              ]},
              "messages": {"checks": [
                {"id": "1", "text": "TCO 30% 절감", "pass": true},
                {"id": "2", "text": "무중단 전환", "pass": false}
              ]}
            }
            """;

    // Q&A 리포트 (QA_REPORT_API.md 모양): 질문 1 + 꼬리질문 2(맞음 · 부분 맞음) + 끼어들기 1(답변 없음 — summary.answers에는 안 들어감)
    private static final String QA_REPORT = """
            {
              "practice": 2,
              "summary": {"answers": 3, "followups": 2},
              "sets": [{"n": 1, "items": [
                {"kind": "question", "verdict": "틀림"},
                {"kind": "followup", "verdict": "맞음"},
                {"kind": "followup", "verdict": "부분 맞음"},
                {"kind": "interjection", "verdict": null, "tags": ["답변 없음"]}
              ]}],
              "unanswered": [
                {"question": "q1", "reason": "답 못함"},
                {"question": "q2", "reason": "시간이 없어 묻지 못함"}
              ]
            }
            """;

    // 연습 시각을 정해서 만든 회차 (엔진에서 가져온 회차). 점수·리포트는 날짜 테스트와 상관없는 값
    private Attempt importedAttempt(int attemptNo, LocalDateTime rehearsedAt) {
        return Attempt.imported(null, attemptNo, "engine-" + attemptNo, "0.6", 3.5, 300.0, rehearsedAt, null);
    }

    private void assertMetric(CompareView view, String key, List<String> values, String deltaText, BadgeLevel deltaLevel) {
        CompareMetric metric = view.metrics().stream().filter(m -> m.key().equals(key)).findFirst().orElseThrow();
        assertThat(metric.values()).as(key + " values").isEqualTo(values);
        assertThat(metric.deltaText()).as(key + " deltaText").isEqualTo(deltaText);
        assertThat(metric.deltaLevel()).as(key + " deltaLevel").isEqualTo(deltaLevel);
    }

    private Attempt attempt(int attemptNo, Double totalScore, String reportJson) {
        return attempt(attemptNo, totalScore, reportJson, "0.6");
    }

    private Attempt attempt(int attemptNo, Double totalScore, String reportJson, String rubricVersion) {
        Attempt attempt = Attempt.uploaded(null, attemptNo);
        // 상태 전이 가드 때문에 UPLOADING → ANALYZING → DONE 순서로만 만들 수 있음
        attempt.markAnalyzing("engine-" + attemptNo);
        attempt.markDone("engine-" + attemptNo, rubricVersion, totalScore, null, reportJson);
        return attempt;
    }

    // 엔진 report.json에서 회차 비교가 읽는 칸만 흉내 낸 것. missed = 전달하지 못한 메시지 수 (5개 중)
    private String report(double spm, double spmScore, double gazeRatio, int fillerCount, int missed, List<String> goals) {
        StringBuilder checks = new StringBuilder();
        for (int i = 0; i < 5; i++) {
            checks.append(i == 0 ? "" : ",").append("{\"id\":\"").append(i + 1).append("\",\"pass\":").append(i >= missed).append("}");
        }
        StringBuilder goalJson = new StringBuilder();
        for (String goal : goals) {
            goalJson.append(goalJson.isEmpty() ? "" : ",").append("{\"kind\":\"metric\",\"text\":\"").append(goal).append("\"}");
        }
        return """
                {
                  "total_items": ["speech_rate", "delivery"],
                  "metrics": {
                    "spm": {"value": %s, "label": "평균 발화 속도", "text": "x"},
                    "gaze_front_ratio": {"value": %s},
                    "filler_count": {"value": %s}
                  },
                  "items": {"speech_rate": {"parts": [{"metric": "fast_ratio", "score": 1.0}, {"metric": "spm", "score": %s}]}},
                  "messages": {"checks": [%s]},
                  "goals": [%s]
                }
                """.formatted(spm, gazeRatio, fillerCount, spmScore, checks, goalJson);
    }
}
