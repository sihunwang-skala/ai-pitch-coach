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
        if (!slides.isArray() || slides.isEmpty() || slides.size() > TimelineLimits.MAX_SLIDES) {
            return null; // 장 구분 없이 분석한 리포트
        }
        List<Double> perSecondSpm = perSecond(report.path("series").path("spm"));
        List<SlideSpan> spans = new ArrayList<>();
        boolean estimated = false;
        int barsLeft = TimelineLimits.MAX_SECONDS / BAR_SEC + TimelineLimits.MAX_SLIDES;
        Double duration = second(report.path("duration"));
        int order = 0;
        for (JsonNode slide : slides) {
            order++;
            Double start = second(slide.path("start"));
            Double end = second(slide.path("end"));
            if (end != null && duration != null) {
                end = Math.min(end, duration);
            }
            List<Integer> bars = start == null || end == null ? List.of() : speedBars(perSecondSpm, start, end, barsLeft);
            barsLeft -= bars.size();
            JsonNode spm = slide.path("spm");
            spans.add(new SlideSpan(order, page(slide), blankToNull(text(slide.path("title"))), start, end,
                    second(slide.path("dur")), slide.path("improve").asInt(0),
                    spm.isNumber() ? Integer.valueOf(spm.asInt()) : null,
                    slide.path("skipped").asBoolean(false),
                    bars));
            estimated |= slide.path("estimated").asBoolean(false);
        }
        return new SlideTimeline(duration, FAST_SPM, BAR_SEC, estimated, spans);
    }

    /**
     * 장 하나의 말 빠르기 막대: [start, end) 구간을 BAR_SEC초씩 잘라, 칸마다 1초 말 속도의 평균(반올림).
     * perSecondSpm.get(i) = i초~i+1초의 말 속도 (말이 없으면 null)
     */
    static List<Integer> speedBars(List<Double> perSecondSpm, double start, double end) {
        return speedBars(perSecondSpm, start, end, TimelineLimits.MAX_SECONDS / BAR_SEC + 1);
    }

    private static List<Integer> speedBars(List<Double> perSecondSpm, double start, double end, int limit) {
        if (!TimelineLimits.validSecond(start) || !TimelineLimits.validSecond(end) || start >= end) {
            return List.of();
        }
        List<Integer> bars = new ArrayList<>();
        // 칸 시작 초: start를 내림한 초부터 BAR_SEC씩, end 전까지 (12.4~31.0 → 12, 17, 22, 27)
        for (int barStart = (int) Math.floor(start); barStart < end && bars.size() < limit; barStart += BAR_SEC) {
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

    /**
     * 예전 리포트용: 구간 지적(findings[].slide)의 장 번호를 쪽 번호로.
     * 11/27 전 엔진은 지적 시작 시각이 든 장의 n을 넣었는데, 영상에서 찾은 장은 n이 쪽 번호가 아닐 수 있어서(page())
     * 그 장을 시각으로 다시 찾아 page를 씀. 지금 엔진은 처음부터 page를 넣어서(scoring.attach_slides) 같은 값이 나옴.
     * 영상에서 찾은 장이 아니거나 시각으로 못 찾으면 엔진 값 그대로
     */
    static Integer pageAt(JsonNode slides, Integer engineSlide, Double startSec) {
        if (startSec == null || !TimelineLimits.validSecond(startSec) || !slides.isArray() || slides.size() > TimelineLimits.MAX_SLIDES) {
            return engineSlide;
        }
        for (JsonNode slide : slides) {
            Double start = second(slide.path("start"));
            Double end = second(slide.path("end"));
            if (start != null && end != null && start <= startSec && startSec < end) {
                return "video".equals(text(slide.path("source"))) ? page(slide) : engineSlide;
            }
        }
        return engineSlide;
    }

    // 발표 자료 쪽 번호. 모르면 null
    // 영상에서 장을 찾은 구간(source = "video", 형식 1.6)은 n이 쪽 번호가 아닐 수 있음: 쪽을 못 알아보면 엔진이 n에
    // 몇 번째 구간인지(visit)를 넣음 → page 칸을 따로 봄. 같은 장으로 돌아가면 같은 page가 두 번 나옴 (엔진 pipeline.slide_info)
    private static Integer page(JsonNode slide) {
        JsonNode page = "video".equals(text(slide.path("source"))) ? slide.path("page") : slide.path("n");
        return page.isNumber() ? page.asInt() : null;
    }

    // series.spm = [값, 값, null, …] (1초마다) → List<Double>, 숫자가 아니면 null
    private static List<Double> perSecond(JsonNode array) {
        List<Double> values = new ArrayList<>();
        for (JsonNode value : array) {
            if (values.size() >= TimelineLimits.MAX_SECONDS + 1) {
                break;
            }
            values.add(number(value));
        }
        return values;
    }

    private static Double second(JsonNode node) {
        Double value = number(node);
        return value != null && TimelineLimits.validSecond(value) ? value : null;
    }

    private static Double number(JsonNode node) {
        return node.isNumber() && Double.isFinite(node.asDouble()) ? node.asDouble() : null;
    }

    private static String text(JsonNode node) {
        return node.isString() ? node.asString() : null;
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }
}
