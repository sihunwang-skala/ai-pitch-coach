package com.captainq.coach.document.dto;

import com.captainq.coach.document.DocumentType;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;

// 문서 업로드 주소 받기 요청 (POST /api/proposals/{proposalId}/documents/uploads)
// 파일 이름은 확장자 검사와 저장소 키의 확장자에만 씀
public record DocumentUploadRequest(
        @NotNull(message = "문서 종류를 골라 주세요") DocumentType type,
        @NotBlank(message = "파일 이름이 없어요") String fileName,
        @NotNull @Positive(message = "빈 파일은 올릴 수 없어요") Long sizeBytes
) {}
