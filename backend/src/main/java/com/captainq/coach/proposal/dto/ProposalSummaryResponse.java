package com.captainq.coach.proposal.dto;

import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalProgress;
import com.captainq.coach.proposal.ProposalStatus;

import java.time.LocalDate;
import java.time.LocalDateTime;

// 내 제안 카드 하나 (GET /api/proposals)
public record ProposalSummaryResponse(
        Long id,
        String title,
        String clientName,
        LocalDate presentationDate,
        int currentStep,        // 준비 단계 1~4 (ProposalProgress — 제안 홈과 같은 규칙)
        boolean scriptImported, // 발표 대본을 올렸는지 (카드의 ② 발표 스크립트 ✓, 제안 홈 scriptImported와 같음)
        boolean qaPracticed,    // 질의응답 연습 리포트가 있는지 (카드의 ④ 질의응답 연습 ✓, 제안 홈 qaPracticed와 같음)
        ProposalStatus status,  // 발표일이 지났으면 COMPLETED ('지난 발표'). 발표 당일까지는 IN_PROGRESS
        Integer latestScore,    // 가장 최근 끝난 회차의 발표 점수(100점). 리허설 전이면 null
        Integer supplementCount,
        LocalDateTime lastWorkedAt
) {
    /**
     * @param qaPracticed 질의응답 연습 리포트가 있는지 (제안 홈 ④ 완료와 같은 기준)
     * @param today 오늘 (한국 날짜). 발표일이 이보다 앞이면 '지난 발표'로 보냄 — 완료로 바꾸는 버튼이 없어서 날짜로 정함
     */
    public static ProposalSummaryResponse from(Proposal proposal, ProposalProgress progress, boolean qaPracticed,
                                               LocalDate today) {
        LocalDate date = proposal.getPresentationDate();
        boolean past = proposal.getStatus() == ProposalStatus.COMPLETED || (date != null && date.isBefore(today));
        return new ProposalSummaryResponse(proposal.getId(),
                proposal.getTitle(),
                proposal.getClientName(),
                date,
                progress.currentStep(),
                proposal.isScriptImported(),
                qaPracticed,
                past ? ProposalStatus.COMPLETED : ProposalStatus.IN_PROGRESS,
                progress.latestScore(),
                null,
                proposal.getUpdatedAt());
    }
}
