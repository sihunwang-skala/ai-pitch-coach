package com.captainq.coach.proposal.dto;

import com.captainq.coach.proposal.PresentationStrategy;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;

// 제안 수정 요청 — 설정 폼의 편집 가능한 값 전체
public record ProposalUpdateRequest(
        @NotBlank(message = "제안 이름을 입력해 주세요")
        @Size(max = 255, message = "제안 이름은 255자까지 쓸 수 있어요")
        String title,
        @Size(max = 255, message = "발주처는 255자까지 쓸 수 있어요") String clientName,
        LocalDate proposalDueDate,
        LocalDate presentationDate,
        @Positive(message = "시간은 1분 이상이어야 해요") Integer presentationMinutes,
        @Positive(message = "시간은 1분 이상이어야 해요") Integer qaMinutes,
        PresentationStrategy presentationStrategy // 제안 전략. null이면 '안 고름'으로 바꿈 (폼 값 전체를 보내는 PATCH라서)
) {}

