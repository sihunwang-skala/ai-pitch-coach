package com.captainq.coach.attempt.dto;

import com.captainq.coach.attempt.VideoSource;
import jakarta.validation.constraints.NotNull;

// 회차 만들기 요청 — 파일 업로드인지 앱에서 녹화인지 (ENGINE은 가져오기 API 전용이라 여기서 받지 않음)
public record AttemptCreateRequest(
        @NotNull(message = "영상을 어떻게 올릴지 골라 주세요") VideoSource videoSource
) {}
