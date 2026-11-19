package com.captainq.coach.video.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;

// 업로드 주소 받기 요청 (POST /api/videos/uploads)
public record VideoUploadRequest(
        @NotNull(message = "회차를 골라 주세요") Long attemptId,
        @NotBlank(message = "파일 이름이 없어요") String fileName,
        @NotBlank(message = "영상 형식을 알 수 없어요") String contentType,
        @NotNull @Positive(message = "빈 영상은 올릴 수 없어요") Long sizeBytes
) {}
