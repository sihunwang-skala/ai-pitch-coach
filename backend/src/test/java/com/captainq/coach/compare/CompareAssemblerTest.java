package com.captainq.coach.compare;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.compare.dto.CompareView;
import com.captainq.coach.compare.dto.CompareView.CompareMetric;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;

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
                .containsExactly(tuple(1, 3.3), tuple(2, 3.9));
        assertMetric(view, "SPEED", List.of("362", "328"), "−34", BadgeLevel.GOOD); // 느려졌지만 속도 점수가 올라서 GOOD
        assertMetric(view, "GAZE", List.of("55%", "68%"), "+13%p", BadgeLevel.GOOD);
        assertMetric(view, "FILLER", List.of("21회", "14회"), "−7", BadgeLevel.GOOD);
        assertMetric(view, "OMISSION", List.of("4곳", "2곳"), "−2", BadgeLevel.GOOD);
        assertMetric(view, "SCORE", List.of("3.3", "3.9"), "+0.6", BadgeLevel.GOOD);
        assertThat(view.coachingPoints()).containsExactly("메시지 3 전달하기", "군말 줄이기"); // 마지막 회차 것만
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
        assertMetric(view, "SCORE", List.of("3.9", "3.5"), "−0.4", BadgeLevel.BAD);
    }

    @Test
    void 회차가_하나면_변화를_내지_않음() {
        Attempt only = attempt(1, 3.3, report(362.0, 2.0, 0.55, 21, 4, List.of()));

        CompareView view = assembler.assemble(List.of(only));

        assertMetric(view, "GAZE", List.of("55%"), null, null);
        assertMetric(view, "SCORE", List.of("3.3"), null, null);
    }

    @Test
    void 리포트에_값이_없거나_깨져_있으면_자리표시() {
        Attempt broken = attempt(1, 3.0, "{깨진 json");
        Attempt noMessages = attempt(2, 3.4, "{\"metrics\":{\"spm\":{\"value\":300}},\"messages\":null}");

        CompareView view = assembler.assemble(List.of(broken, noMessages));

        assertMetric(view, "SPEED", List.of("-", "300"), null, null);
        assertMetric(view, "OMISSION", List.of("-", "-"), null, null);
        assertMetric(view, "SCORE", List.of("3.0", "3.4"), "+0.4", BadgeLevel.GOOD);
        assertThat(view.coachingPoints()).isEmpty();
    }

    private void assertMetric(CompareView view, String key, List<String> values, String deltaText, BadgeLevel deltaLevel) {
        CompareMetric metric = view.metrics().stream().filter(m -> m.key().equals(key)).findFirst().orElseThrow();
        assertThat(metric.values()).as(key + " values").isEqualTo(values);
        assertThat(metric.deltaText()).as(key + " deltaText").isEqualTo(deltaText);
        assertThat(metric.deltaLevel()).as(key + " deltaLevel").isEqualTo(deltaLevel);
    }

    private Attempt attempt(int attemptNo, Double totalScore, String reportJson) {
        Attempt attempt = Attempt.uploaded(null, attemptNo);
        // 상태 전이 가드 때문에 UPLOADING → ANALYZING → DONE 순서로만 만들 수 있음
        attempt.markAnalyzing();
        attempt.markDone("engine-" + attemptNo, "0.6", totalScore, reportJson);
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
