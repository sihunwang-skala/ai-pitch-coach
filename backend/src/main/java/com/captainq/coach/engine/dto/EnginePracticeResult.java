package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 엔진 부분 연습 결과 (C6: PracticeView.result와 같은 내용, snake_case). 전체 점수·누락·findings는 없음
 */
public record EnginePracticeResult(
        @JsonProperty("said_text") String saidText,
        @JsonProperty("duration_sec") Double durationSec,
        Check content,
        @JsonProperty("line_check") Check lineCheck,
        @JsonProperty("pause_comparison") PauseComparison pauseComparison,
        List<Pause> pauses,
        @JsonProperty("rate_sps") Double rateSps,
        String gesture,
        Original original
) {

    public record Check(Boolean ok, List<String> missing, List<String> changed) {
    }

    public record PauseComparison(
            String status,
            @JsonProperty("original_sec") Double originalSec,
            @JsonProperty("current_sec") Double currentSec,
            @JsonProperty("delta_sec") Double deltaSec
    ) {
    }

    public record Pause(@JsonProperty("after_text") String afterText, Double sec) {
    }

    public record Original(String quote, Double t0, Double t1, @JsonProperty("rate_sps") Double rateSps,
                           List<Pause> pauses) {
    }
}
