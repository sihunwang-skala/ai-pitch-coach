package com.captainq.coach.proposal.dto;

import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalStatus;

import java.time.LocalDate;
import java.time.LocalDateTime;

public record ProposalSummaryResponse(
        Long id,
        String title,
        String clientName,
        LocalDate presentationDate,
        int currentStep,
        ProposalStatus status,
        Double latestScore, // 이전 회차 없으면 → null
        Integer supplementCount,
        LocalDateTime lastWorkedAt
) {
    public static ProposalSummaryResponse from(Proposal proposal){
        return new ProposalSummaryResponse(proposal.getId(),
                proposal.getTitle(),
                proposal.getClientName(),
                proposal.getPresentationDate(),
                proposal.getCurrentStep(),
                proposal.getStatus(),
                null,
                null,
                proposal.getUpdatedAt());
    }
}
