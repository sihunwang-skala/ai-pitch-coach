package com.captainq.coach.attempt.dto;

import com.captainq.coach.engine.dto.EngineReportRow;

import java.time.LocalDateTime;

// "엔진 결과 불러오기" 목록의 한 줄 — 가져올 수 있는 엔진 리포트
public record ImportCandidateResponse(
        String engineReportId,
        String title,               // 엔진 화면에서 붙은 이름 (예 "동영상 2026. 11. 9. 14.04")
        LocalDateTime rehearsedAt,  // 연습한 시각, 한국 시간
        Double durationSec,
        Double totalScore           // 5점 만점
) {
    public static ImportCandidateResponse from(EngineReportRow row) {
        return new ImportCandidateResponse(
                row.engineReportId(),
                row.title(),
                row.createdAtInSeoul(),
                row.durationSec(),
                row.totalScore());
    }
}
