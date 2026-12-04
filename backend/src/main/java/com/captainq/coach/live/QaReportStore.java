package com.captainq.coach.live;

import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Optional;

// 질의응답 리포트·다시 출제 기록의 DB 일 (짧은 트랜잭션). Q&A 서버 호출은 QaReportService가 트랜잭션 밖에서
@Component
@RequiredArgsConstructor
public class QaReportStore {

    private final QaReportRepository qaReportRepository;
    private final QaReviewStateRepository qaReviewStateRepository;
    private final ProposalRepository proposalRepository;
    private final LiveSessionService liveSessionService;

    // 같은 발표·연습이면 덮고, 처음이면 새로. 동시에 두 번 처음 저장하면 유니크 제약에 걸림 → 부르는 쪽이 넘김
    @Transactional
    public void saveReport(Long proposalId, String talkId, int practice, String reportJson) {
        qaReportRepository.findByProposalIdAndTalkIdAndPractice(proposalId, talkId, practice)
                .ifPresentOrElse(report -> report.replace(reportJson),
                        () -> qaReportRepository.save(new QaReport(
                                proposalRepository.getReferenceById(proposalId), talkId, practice, reportJson)));
    }

    @Transactional
    public boolean saveReviewState(Long proposalId, String talkId, String stateJson) {
        if (proposalRepository.findByIdForUpdate(proposalId).isEmpty()
                || liveSessionService.findCurrentTalk(proposalId)
                        .filter(source -> talkId.equals(source.talkId())).isEmpty()) {
            return false;
        }
        qaReviewStateRepository.findByProposalId(proposalId)
                .ifPresentOrElse(state -> state.replace(stateJson),
                        () -> qaReviewStateRepository.save(new QaReviewState(
                                proposalRepository.getReferenceById(proposalId), stateJson)));
        return true;
    }

    // 이 제안의 저장한 연습 리포트 수 — 연습 목록의 'N회차'
    @Transactional(readOnly = true)
    public long countReports(Long proposalId) {
        return qaReportRepository.countByProposalId(proposalId);
    }

    @Transactional(readOnly = true)
    public Optional<String> findReport(Long proposalId, String talkId, int practice) {
        return qaReportRepository.findByProposalIdAndTalkIdAndPractice(proposalId, talkId, practice)
                .map(QaReport::getReportJson);
    }

    @Transactional(readOnly = true)
    public Optional<String> findLatestReport(Long proposalId) {
        return qaReportRepository.findLatestPractice(proposalId).map(QaReport::getReportJson);
    }

    @Transactional(readOnly = true)
    public List<QaReport> findRecentReports(Long proposalId) {
        return qaReportRepository.findRecentPractices(proposalId);
    }

    @Transactional(readOnly = true)
    public Optional<String> findReport(Long proposalId, Long reportId) {
        return qaReportRepository.findByIdAndProposalId(reportId, proposalId).map(QaReport::getReportJson);
    }

    @Transactional(readOnly = true)
    public Optional<String> findReviewState(Long proposalId) {
        return qaReviewStateRepository.findByProposalId(proposalId).map(QaReviewState::getStateJson);
    }
}
