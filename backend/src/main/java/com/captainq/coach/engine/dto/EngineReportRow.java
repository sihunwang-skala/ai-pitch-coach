package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.Map;

// 엔진 GET /api/reports 목록의 한 줄 (쓰는 칸만, 나머지 칸은 무시)
// 엔진 이름(snake_case·짧은 이름)은 @JsonProperty로 연결하고, 우리 코드에선 Attempt와 같은 이름으로 씀
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineReportRow(
        @JsonProperty("id") String engineReportId,
        String status,                                          // DONE / RUNNING / FAILED
        String title,
        @JsonProperty("created") OffsetDateTime createdAt,      // 엔진이 "+09:00"까지 붙여 줌. Jackson은 같은 순간을 UTC(Z)로 담음
        @JsonProperty("duration") Double durationSec,
        @JsonProperty("total") Double totalScore,               // 5점 만점
        @JsonProperty("project_id") String engineProjectId,
        @JsonProperty("items") Map<String, Double> scoresByItem // 항목별 점수, 못 잰 항목은 null
) {

    // 연습한 시각을 한국 시간으로 (UTC로 담긴 값을 그대로 toLocalDateTime() 하면 9시간 틀림)
    public LocalDateTime createdAtInSeoul() {
        return createdAt == null ? null : createdAt.atZoneSameInstant(ZoneId.of("Asia/Seoul")).toLocalDateTime();
    }
}
