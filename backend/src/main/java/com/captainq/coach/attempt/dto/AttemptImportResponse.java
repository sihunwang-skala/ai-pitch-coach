package com.captainq.coach.attempt.dto;

// 엔진 리포트 가져오기 응답 — 새로 만든 회차 id (프론트는 이 id로 리포트 화면으로 이동)
public record AttemptImportResponse(Long attemptId) {}
