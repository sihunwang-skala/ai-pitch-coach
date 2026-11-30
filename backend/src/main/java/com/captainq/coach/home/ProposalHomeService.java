package com.captainq.coach.home;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.attempt.ReportDigest;
import com.captainq.coach.attempt.ReportDigestReader;
import com.captainq.coach.document.Document;
import com.captainq.coach.document.DocumentRepository;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.home.dto.ProposalHomeView;
import com.captainq.coach.home.dto.ProposalHomeView.HomeAttempt;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Optional;

// 제안 홈 (GET /api/proposals/{proposalId}/home) — 제안 하나의 준비 현황
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ProposalHomeService {

    private final ProposalRepository proposalRepository;
    private final AttemptRepository attemptRepository;
    private final DocumentRepository documentRepository;
    private final ReportDigestReader reportDigestReader;

    public ProposalHomeView getHome(Long proposalId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        List<Attempt> attempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId);

        // 끝난 회차만 숫자로 (분석 중·실패 회차는 리포트가 없음). 회차 순
        List<ReportDigest> digests = attempts.stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE)
                .map(reportDigestReader::read)
                .toList();
        boolean analyzing = attempts.stream().anyMatch(attempt -> attempt.getStatus() == AttemptStatus.ANALYZING);
        ReportDigest latest = digests.isEmpty() ? null : digests.getLast();

        Optional<Document> slides = documentRepository.findByProposalIdAndType(proposalId, DocumentType.SLIDES);
        Integer slidePageCount = slides.map(document -> document.getPageCount() == null ? 0 : document.getPageCount())
                .orElse(null);

        return new ProposalHomeView(
                proposal.getPresentationMinutes(), slidePageCount, slides.isPresent(), analyzing,
                digests.stream().map(ProposalHomeService::toHomeAttempt).toList(),
                HomeTodoPlanner.plan(slides.isPresent(), analyzing, latest, proposal.getPresentationMinutes()));
    }

    private static HomeAttempt toHomeAttempt(ReportDigest digest) {
        return new HomeAttempt(digest.attemptId(), digest.attemptNo(), digest.durationSec(),
                digest.messagesDelivered(), digest.messagesTotal(), digest.fillerCount(), digest.fillerInRange());
    }
}
