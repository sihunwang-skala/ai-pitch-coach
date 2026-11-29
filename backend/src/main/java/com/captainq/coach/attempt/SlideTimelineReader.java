package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.SlideTimeline;
import com.captainq.coach.attempt.dto.SlideTimeline.SlideSpan;
import tools.jackson.databind.JsonNode;

import java.util.ArrayList;
import java.util.List;

/**
 * report.json → 장별 시간 · 말 빠르기 막대(SlideTimeline). ReportAssembler가 부름. ReportEvidenceReader처럼 static 메서드만.
 * 칸 설명: slides[]는 analysis/pipeline.py slide_info, 1초 말 속도 series.spm은 audio.analyze_audio
 */
final class SlideTimelineReader {

    // 기준표 0.9 발화 속도(spm) 만점 범위 [260, 350]의 위쪽 끝. 이보다 빠르면 주황
    // report.json에 기준표 숫자가 없어서 여기 적어 둠 → 기준표의 spm ideal이 바뀌면 같이 바꾸기
    static final int FAST_SPM = 350;
    // 막대 하나 = 5초. 1초 값(앞뒤 3초 평균)을 그대로 쓰면 막대가 너무 촘촘하고, 10초면 장이 짧을 때 막대가 1~2개뿐
    static final int BAR_SEC = 5;

    private SlideTimelineReader() {
    }

    static SlideTimeline read(JsonNode report) {
        JsonNode slides = report.path("slides");
        if (!slides.isArray() || slides.isEmpty()) {
            return null; // 장 구분 없이 분석한 리포트
        }
        List<Double> perSecondSpm = perSecond(report.path("series").path("spm"));
        List<SlideSpan> spans = new ArrayList<>();
        boolean estimated = false;
        for (JsonNode slide : slides) {
            Double start = number(slide.path("start"));
            Double end = number(slide.path("end"));
            JsonNode spm = slide.path("spm");
            spans.add(new SlideSpan(slide.path("n").asInt(0), blankToNull(text(slide.path("title"))), start, end,
                    number(slide.path("dur")), slide.path("improve").asInt(0),
                    spm.isNumber() ? Integer.valueOf(spm.asInt()) : null,
                    slide.path("skipped").asBoolean(false),
                    start == null || end == null ? List.of() : speedBars(perSecondSpm, start, end)));
            estimated |= slide.path("estimated").asBoolean(false);
        }
        return new SlideTimeline(number(report.path("duration")), FAST_SPM, BAR_SEC, estimated, spans);
    }

    /**
     * 장 하나의 말 빠르기 막대: [start, end) 구간을 BAR_SEC초씩 잘라, 칸마다 1초 말 속도의 평균(반올림).
     * perSecondSpm.get(i) = i초~i+1초의 말 속도 (말이 없으면 null)
     */
    static List<Integer> speedBars(List<Double> perSecondSpm, double start, double end) {
        List<Integer> bars = new ArrayList<>();
        // 칸 시작 초: start를 내림한 초부터 BAR_SEC씩, end 전까지 (12.4~31.0 → 12, 17, 22, 27)
        for (int barStart = (int) Math.floor(start); barStart < end; barStart += BAR_SEC) {
            double sum = 0;
            int count = 0;
            // 이 칸의 초: barStart ~ barStart+BAR_SEC-1. 단 장 끝(end)과 1초 값 목록 길이를 넘지 않게
            for (int second = barStart;
                 second < barStart + BAR_SEC && second < end && second < perSecondSpm.size();
                 second++) {
                Double spm = perSecondSpm.get(second);
                if (spm != null) { // 말이 없던 초는 평균에서 뺌
                    sum += spm;
                    count++;
                }
            }
            // 값이 하나도 없으면(말이 없었거나 목록 밖) null → 화면에서 막대 없이 빈자리
            bars.add(count == 0 ? null : (int) Math.round(sum / count));
        }
        return bars;
    }

    // series.spm = [값, 값, null, …] (1초마다) → List<Double>, 숫자가 아니면 null
    private static List<Double> perSecond(JsonNode array) {
        List<Double> values = new ArrayList<>();
        for (JsonNode value : array) {
            values.add(number(value));
        }
        return values;
    }

    private static Double number(JsonNode node) {
        return node.isNumber() ? node.asDouble() : null;
    }

    private static String text(JsonNode node) {
        return node.isString() ? node.asString() : null;
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }
}
