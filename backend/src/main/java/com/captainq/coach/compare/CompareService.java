package com.captainq.coach.compare;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.compare.dto.CompareView;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.LiveSessionService;
import com.captainq.coach.live.QaReport;
import com.captainq.coach.live.QaReportRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class CompareService {

    private final ProposalRepository proposalRepository;
    private final AttemptRepository attemptRepository;
    private final CompareAssembler compareAssembler;
    private final LiveSessionService liveSessionService;
    private final QaReportRepository qaReportRepository;

    // 회차 비교 화면. 분석이 끝난 회차만 비교에 넣는다 (분석 중·실패는 점수가 없음). 주인 확인은 ProposalAccessInterceptor
    public CompareView getCompare(Long proposalId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        List<Attempt> doneAttempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId)
                .stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE)
                .toList();
        return compareAssembler.assemble(doneAttempts, qaReports(proposalId, doneAttempts),
                proposal.getPresentationMinutes());
    }

    /**
     * 회차마다 그 회차 발표(talk)로 한 질의응답의 마지막 연습 리포트. 질의응답 접속권도 같은 talk_id로 발표를 고름.
     * Q&A 리포트는 리포트 탭을 열 때 저장되므로(QaReportService), 연습만 하고 리포트를 안 연 연습은 아직 없음
     */
    private Map<Long, String> qaReports(Long proposalId, List<Attempt> attempts) {
        Map<Long, String> reports = new HashMap<>();
        for (Attempt attempt : attempts) {
            String talkId = liveSessionService.talkIdFor(attempt.getId());
            qaReportRepository.findFirstByProposalIdAndTalkIdOrderByPracticeDesc(proposalId, talkId)
                    .map(QaReport::getReportJson)
                    .ifPresent(json -> reports.put(attempt.getId(), json));
        }
        return reports;
    }
}
