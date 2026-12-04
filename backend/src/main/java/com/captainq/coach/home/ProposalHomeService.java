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
import com.captainq.coach.live.QaReportRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

// 제안 홈 (GET /api/proposals/{proposalId}/home) — 제안 하나의 준비 현황
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ProposalHomeService {

    // 이 시간 안에 만든 UPLOADING 회차만 "올리는 중"으로 봄. 업로드 주소 유효 15분(storage.upload-url-ttl) + 올리는 시간 여유
    // 영상 한도 3GiB를 10Mbps로 올리면 약 43분이라, 30분이면 올리는 도중 표시가 사라짐 → 60분 (#294에서 미뤄 둔 것)
    static final Duration UPLOAD_IN_PROGRESS = Duration.ofMinutes(60);

    private final ProposalRepository proposalRepository;
    private final AttemptRepository attemptRepository;
    private final DocumentRepository documentRepository;
    private final ReportDigestReader reportDigestReader;
    private final QaReportRepository qaReportRepository; // 질의응답 연습을 했는지 (저장된 리포트)

    public ProposalHomeView getHome(Long proposalId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        List<Attempt> attempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId);

        // 끝난 회차만 숫자로 (분석 중·실패 회차는 리포트가 없음). 회차 순
        List<ReportDigest> digests = attempts.stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE)
                .map(reportDigestReader::read)
                .toList();
        // 올리는 중도 같이 셈: 영상을 올리는 동안 홈에 "첫 리허설 하기"가 뜨지 않게 (#115 리뷰 1)
        LocalDateTime now = LocalDateTime.now();
        boolean analyzing = attempts.stream().anyMatch(attempt -> attempt.getStatus() == AttemptStatus.ANALYZING
                || attempt.isUploadInProgress(UPLOAD_IN_PROGRESS, now));
        ReportDigest latest = digests.isEmpty() ? null : digests.getLast();

        Optional<Document> slides = documentRepository.findByProposalIdAndType(proposalId, DocumentType.SLIDES);
        // 안 올렸거나 장 수를 모르면 null (올렸는지는 slidesUploaded가 알려 줌). 0을 "모름"으로 쓰지 않음 (#115 리뷰 2)
        Integer slidePageCount = slides.map(Document::getPageCount).orElse(null);

        // 질의응답 리포트는 리포트 탭을 열거나 다음 연습을 시작할 때 저장됨 → 연습만 하고 둘 다 안 했으면 아직 false
        boolean qaPracticed = qaReportRepository.existsByProposalId(proposalId);

        return new ProposalHomeView(
                proposal.getPresentationMinutes(), slidePageCount, slides.isPresent(), proposal.isScriptImported(),
                analyzing, qaPracticed,
                digests.stream().map(ProposalHomeService::toHomeAttempt).toList(),
                HomeTodoPlanner.plan(slides.isPresent(), analyzing, latest, proposal.getPresentationMinutes(), qaPracticed));
    }

    private static HomeAttempt toHomeAttempt(ReportDigest digest) {
        return new HomeAttempt(digest.attemptId(), digest.attemptNo(), digest.durationSec(),
                digest.messagesDelivered(), digest.messagesTotal(), digest.fillerCount(), digest.fillerInRange());
    }
}
