package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;

// 엔진 report.json 원본(GET /api/reports/{id})에서 가져오기에 필요한 맨 위 칸만 읽은 것
// 원본 전체는 Attempt.reportJson에 문자열 그대로 저장하고, 여기 칸들은 검사·비교용으로만 씀 (컨벤션 6절)
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineReportHeader(
        String schemaVersion,                                   // report.json 모양 버전 (예 "1.1"). 옛 리포트엔 없음(null)
        String status,                                          // DONE / FAILED. 옛 리포트엔 없음(null)
        @JsonProperty("id") String engineReportId,
        @JsonProperty("created") OffsetDateTime createdAt,
        @JsonProperty("duration") Double durationSec,
        @JsonProperty("project_id") String engineProjectId,
        @JsonProperty("rubric_version") String rubricVersion,   // 점수 기준표 버전 (점수 비교는 같은 버전끼리만)
        @JsonProperty("total") Double totalScore,
        String attemptId,                                       // 분석 접수 때 보낸 회차 id 그대로 (글자). 가져온·옛 리포트엔 없음(null)
        EngineError error                                       // 실패한 리포트만 {code, message}. 성공이면 null
) {

    // 엔진 실패 이유 — code는 엔진 예외 이름 (예 "MediaUrlExpired")
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record EngineError(String code, String message) {}

    // 영상 주소가 만료돼서 실패했는지 (다시 요청하면 될 수 있음)
    public boolean isMediaUrlExpired() {
        return error != null && "MediaUrlExpired".equals(error.code());
    }

    // 우리가 읽을 수 있는 형식인지: 1.x만 (1.0 → 1.1은 칸 추가뿐). 형식 표시가 없는 옛 리포트도 허용
    public boolean isSupportedSchema() {
        return schemaVersion == null || schemaVersion.startsWith("1.");
    }

    // 분석이 끝난 리포트인지. 형식 표시가 없는 옛 리포트는 원본에 status 칸도 없어서(null) 끝난 것으로 봄
    // (엔진 목록도 이런 리포트를 DONE으로 채워 보여 줌 — 후보에 뜨는데 가져오기만 거절되면 안 됨)
    public boolean isDone() {
        return status == null || "DONE".equals(status);
    }

    // 연습한 시각을 한국 시간으로
    public LocalDateTime createdAtInSeoul() {
        return createdAt == null ? null : createdAt.atZoneSameInstant(ZoneId.of("Asia/Seoul")).toLocalDateTime();
    }
}
