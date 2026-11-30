package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.SlideTimeline;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

// report.json → 장별 시간 · 말 빠르기 막대
class SlideTimelineReaderTest {

    private static final JsonMapper JSON = JsonMapper.builder().build();

    private static SlideTimeline read(String reportJson) {
        return SlideTimelineReader.read(JSON.readTree(reportJson));
    }

    // 0초부터 values를 1초씩 (null 섞어 쓰려고 Arrays.asList)
    private static List<Double> seconds(Double... values) {
        return Arrays.asList(values);
    }

    // ── 막대: speedBars (5초 칸마다 1초 말 속도 평균) ──

    @Test
    void 막대_5초씩_잘라_평균을_반올림() {
        // 0~4초 평균 300, 5~9초 평균 (340+341+341+341+341)/5 = 340.8 → 341
        List<Double> spm = seconds(300.0, 300.0, 300.0, 300.0, 300.0, 340.0, 341.0, 341.0, 341.0, 341.0);

        assertThat(SlideTimelineReader.speedBars(spm, 0.0, 10.0)).containsExactly(300, 341);
    }

    @Test
    void 막대_시작은_내림한_초부터이고_마지막_칸은_끝에서_자름() {
        // 2.4~9.0초 → 칸 시작 2, 7. 둘째 칸은 7·8초만 (9초는 end 밖)
        List<Double> spm = seconds(0.0, 0.0, 200.0, 200.0, 200.0, 200.0, 200.0, 400.0, 400.0, 999.0);

        assertThat(SlideTimelineReader.speedBars(spm, 2.4, 9.0)).containsExactly(200, 400);
    }

    @Test
    void 막대_null은_빼고_평균내고_전부_null이면_그_칸은_null() { // 말이 없던 칸
        List<Double> spm = seconds(300.0, null, 310.0, null, null, null, null, null, null, null);

        assertThat(SlideTimelineReader.speedBars(spm, 0.0, 10.0)).containsExactly(305, null);
    }

    @Test
    void 막대_1초_값_목록보다_긴_구간은_목록_밖_칸이_null() { // 영상 끝의 무음 등으로 series가 조금 짧을 때
        List<Double> spm = new ArrayList<>(Collections.nCopies(5, 300.0));

        assertThat(SlideTimelineReader.speedBars(spm, 0.0, 12.0)).containsExactly(300, null, null);
    }

    // ── 장 목록 ──

    @Test
    void 장마다_시각_고칠_점_말_속도_막대를_싣고_건너뛴_장은_막대_없이() {
        SlideTimeline timeline = read("""
                {"duration": 20.0,
                 "series": {"spm": [300, 300, 300, 300, 300, 360, 360, 360, 360, 360]},
                 "slides": [
                   {"n": 1, "title": "표지", "start": 0.0, "end": 10.0, "dur": 10.0, "improve": 2, "spm": 330},
                   {"n": 2, "title": "", "start": null, "end": null, "dur": 0, "improve": 0, "skipped": true, "estimated": true}
                 ]}
                """);

        assertThat(timeline.durationSec()).isEqualTo(20.0);
        assertThat(timeline.fastSpm()).isEqualTo(350);
        assertThat(timeline.estimated()).isTrue(); // 한 장이라도 추정이면 추정
        assertThat(timeline.slides()).extracting("order", "page", "title", "improveCount", "spm", "skipped")
                .containsExactly(tuple(1, 1, "표지", 2, 330, false), tuple(2, 2, null, 0, null, true)); // 빈 제목은 null
        assertThat(timeline.slides().get(1).speedBars()).isEmpty();
    }

    @Test
    void 영상에서_찾은_장은_page로_쪽을_정하고_모르면_null_돌아간_장은_두_번() {
        SlideTimeline timeline = read("""
                {"slides": [
                  {"source": "video", "visit": 1, "page": 3, "n": 3, "start": 0.0, "end": 5.0, "dur": 5.0},
                  {"source": "video", "visit": 2, "page": null, "n": 2, "start": 5.0, "end": 9.0, "dur": 4.0},
                  {"source": "video", "visit": 3, "page": 3, "n": 3, "start": 9.0, "end": 12.0, "dur": 3.0}
                ]}
                """);

        assertThat(timeline.slides()).extracting("order", "page")
                .containsExactly(tuple(1, 3), tuple(2, null), tuple(3, 3)); // n=2는 쪽이 아니라 구간 번호(visit)
    }

    @Test
    void 구간_지적의_장은_영상에서_찾은_장이면_쪽_번호로_바꾸고_모르면_null() {
        JsonNode slides = JSON.readTree("""
                [{"source": "video", "page": 3, "n": 3, "start": 0.0, "end": 5.0},
                 {"source": "video", "page": null, "n": 2, "start": 5.0, "end": 9.0},
                 {"n": 4, "start": 9.0, "end": 12.0}]
                """);

        assertThat(SlideTimelineReader.pageAt(slides, 3, 1.0)).isEqualTo(3);
        assertThat(SlideTimelineReader.pageAt(slides, 2, 6.0)).isNull();      // n=2는 구간 번호라 버림
        assertThat(SlideTimelineReader.pageAt(slides, 4, 10.0)).isEqualTo(4); // 영상이 아닌 장은 엔진 값 그대로
        assertThat(SlideTimelineReader.pageAt(slides, 7, null)).isEqualTo(7);
    }

    @Test
    void 장_구분이_없는_리포트는_null() {
        assertThat(read("{\"slides\": null}")).isNull();
        assertThat(read("{\"slides\": []}")).isNull();
        assertThat(read("{}")).isNull();
    }
}
