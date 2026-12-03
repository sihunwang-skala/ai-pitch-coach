package com.captainq.coach.attempt;

import com.captainq.coach.global.exception.BusinessException;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import static org.assertj.core.api.Assertions.*;

class TimelineLimitsTest {
    private final JsonMapper json = JsonMapper.builder().build();

    @Test
    void normalFramesAndOptionalSlides() {
        var timeline = json.createObjectNode();
        var frames = timeline.putArray("frames");
        for (int i = 0; i <= 100; i++) frames.addObject().put("t", i / 10.0);
        timeline.putArray("slides").addObject().put("t", 0).put("end", 10).put("n", 1);
        assertThat(TimelineLimits.validate(timeline)).isSameAs(timeline);
    }

    @Test
    void checksOrderingDensityAndSlideEndBeforeDispatch() {
        var timeline = json.createObjectNode();
        var frames = timeline.putArray("frames");
        frames.addObject().put("t", 2);
        frames.addObject().put("t", 1);
        assertThatThrownBy(() -> TimelineLimits.validate(timeline)).isInstanceOf(BusinessException.class);
        frames.removeAll();
        for (int i = 0; i <= 20; i++) frames.addObject().put("t", 0);
        assertThatThrownBy(() -> TimelineLimits.validate(timeline)).isInstanceOf(BusinessException.class);
        frames.removeAll();
        timeline.putArray("slides").addObject().put("t", 0).put("end", 7201);
        assertThatThrownBy(() -> TimelineLimits.validate(timeline)).isInstanceOf(BusinessException.class);
    }

    @Test
    void legacyOverlappingSlidesShareOneOutputBudget() {
        var report = json.createObjectNode();
        var slides = report.putArray("slides");
        for (int i = 0; i < 4; i++) slides.addObject().put("start", 0).put("end", 7200);
        int bars = SlideTimelineReader.read(report).slides().stream().mapToInt(s -> s.speedBars().size()).sum();
        assertThat(bars).isLessThanOrEqualTo(3440);
        assertThat(SlideTimelineReader.speedBars(java.util.List.of(), -1, 5)).isEmpty();
        assertThat(SlideTimelineReader.speedBars(java.util.List.of(), 0, 7201)).isEmpty();
    }
}
