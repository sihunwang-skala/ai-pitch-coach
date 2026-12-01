package com.captainq.coach.document.dto;

import com.captainq.coach.document.DocumentType;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

// 업로드 완료 요청 (POST /api/proposals/{proposalId}/documents/complete) — 업로드 주소를 받을 때와 같은 종류·파일 이름 + 받은 uploadKey
public record DocumentCompleteRequest(
        @NotNull(message = "문서 종류를 골라 주세요") DocumentType type,
        @NotBlank(message = "파일 이름이 없어요") String fileName,
        @NotBlank(message = "업로드 키가 없어요") String uploadKey
) {}
