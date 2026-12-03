package com.captainq.coach.proposal.dto;

import com.captainq.coach.proposal.PresentationStrategy;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalStatus;

import java.time.LocalDate;
import java.time.LocalDateTime;

// 제안 상세 응답 — 상세 화면 상단/설정 폼용
public record ProposalDetailResponse(
        Long id,
        String title,
        String clientName,
        LocalDate proposalDueDate,
        LocalDate presentationDate,
        Integer presentationMinutes,
        Integer qaMinutes,
        PresentationStrategy presentationStrategy, // 제안 전략. 안 골랐으면 null
        int currentStep,
        ProposalStatus status,
        String engineProjectId,
        Long latestAttemptId, // 회차 엔티티 생기기 전까지 null
        LocalDateTime createdAt,
        LocalDateTime updatedAt
) {
    public static ProposalDetailResponse from(Proposal proposal) {
        return new ProposalDetailResponse(proposal.getId(),
                proposal.getTitle(),
                proposal.getClientName(),
                proposal.getProposalDueDate(),
                proposal.getPresentationDate(),
                proposal.getPresentationMinutes(),
                proposal.getQaMinutes(),
                proposal.getPresentationStrategy(),
                proposal.getCurrentStep(),
                proposal.getStatus(),
                proposal.getEngineProjectId(),
                null,
                proposal.getCreatedAt(),
                proposal.getUpdatedAt());
    }
}
