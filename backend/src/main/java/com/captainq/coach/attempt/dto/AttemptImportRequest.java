package com.captainq.coach.attempt.dto;

import jakarta.validation.constraints.NotBlank;

// 엔진 리포트 가져오기 요청 — 가져오기 후보 목록에서 고른 리포트 id
public record AttemptImportRequest(
        @NotBlank(message = "가져올 엔진 리포트를 골라 주세요") String engineReportId
) {}
