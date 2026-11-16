package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.time.OffsetDateTime;
import java.util.Map;

// 엔진 GET /api/reports 목록의 한 줄 (쓰는 칸만, 나머지 칸은 무시됨)
// 엔진 이름(snake_case·짧은 이름)은 @JsonProperty로 연결하고, 우리 코드에선 Attempt와 같은 이름으로 씀
public record EngineReportRow(
        @JsonProperty("id") String engineReportId,
        String status,                                          // DONE / RUNNING / FAILED
        String title,
        @JsonProperty("created") OffsetDateTime createdAt,      // 엔진이 "+09:00"까지 붙여 줌 → 저장할 때 LocalDateTime으로 변환
        @JsonProperty("duration") Double durationSec,
        @JsonProperty("total") Double totalScore,               // 5점 만점
        @JsonProperty("project_id") String engineProjectId,
        @JsonProperty("items") Map<String, Double> scoresByItem // 항목별 점수, 못 잰 항목은 null
) {}
