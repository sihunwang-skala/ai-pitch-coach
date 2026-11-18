package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportView;
import com.captainq.coach.engine.dto.EngineReportHeader;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class AttemptService {

    private final AttemptRepository attemptRepository;
    private final ProposalRepository proposalRepository;
    private final ReportAssembler reportAssembler;

    // 발표 리포트 화면. 엔진을 부르지 않고 가져올 때 저장해 둔 report.json으로 만든다
    public ReportView getReport(Long proposalId, Long attemptId) {
        // 주소의 제안과 회차가 서로 맞아야 함 — 다른 제안의 회차 id를 넣어도 보이지 않게 (없는 것과 같이 404)
        Attempt attempt = attemptRepository.findById(attemptId)
                .filter(found -> found.getProposal().getId().equals(proposalId))
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
        // 리포트가 없는 회차: 프론트가 "기다리기"와 "다시 올리기"를 구분할 수 있게 코드를 나눔
        if (attempt.getStatus() == AttemptStatus.FAILED) {
            throw new BusinessException(ErrorCode.ATTEMPT_ANALYSIS_FAILED);
        }
        if (attempt.getStatus() != AttemptStatus.DONE) { // 업로드 중·분석 중
            throw new BusinessException(ErrorCode.REPORT_NOT_READY);
        }
        // 제안 제목은 LAZY라 여기(트랜잭션 안)에서 꺼내 넘김
        return reportAssembler.assemble(attempt, attempt.getProposal().getTitle());
    }

    // 엔진에서 받아 검사까지 끝난 리포트를 새 회차로 저장 (AttemptImportService가 엔진 호출 뒤에 부름)
    // 엔진 호출은 이미 끝났으니, 이 트랜잭션은 DB 작업만 해서 짧게 끝남
    @Transactional
    // engineReportId는 원본 JSON의 id가 아니라 요청으로 받은 값을 씀 — 원본에 id가 없어도 중복 검사가 뚫리지 않게
    public Long saveImported(Long proposalId, String engineReportId, EngineReportHeader header, String reportJson) {
        // 제안을 이 트랜잭션 안에서 다시 꺼냄 — 밖에서 꺼낸 엔티티는 JPA가 관리하지 않아 touch()가 저장되지 않음
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));

        // 엔진을 기다리는 사이 같은 리포트를 다른 요청이 먼저 저장했는지 다시 확인 (버튼 두 번 누름)
        // 그래도 동시에 들어오면 engineReportId unique 제약이 마지막으로 막음
        if (attemptRepository.existsByEngineReportId(engineReportId)) {
            throw new BusinessException(ErrorCode.ATTEMPT_ALREADY_IMPORTED);
        }

        // 다음 회차 번호 = 마지막 회차 번호 + 1, 회차가 없으면 1
        int attemptNo = attemptRepository.findTopByProposalIdOrderByAttemptNoDesc(proposalId)
                .map(lastAttempt -> lastAttempt.getAttemptNo() + 1)
                .orElse(1);

        // 연습 시각은 한국 시간으로 바꾼 값 (createdAt 그대로는 UTC라 9시간 틀림)
        Attempt attempt = Attempt.imported(proposal, attemptNo, engineReportId, header.rubricVersion(),
                header.totalScore(), header.durationSec(), header.createdAtInSeoul(), reportJson);
        Attempt savedAttempt = attemptRepository.save(attempt);

        proposal.touch(); // 내 제안 목록이 최근 작업순이라 위로 올라오게
        return savedAttempt.getId();
    }
}
