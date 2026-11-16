package com.captainq.coach.compare;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.compare.dto.CompareView;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class CompareService {

    private final ProposalRepository proposalRepository;
    private final AttemptRepository attemptRepository;
    private final CompareAssembler compareAssembler;

    // 회차 비교 화면. 분석이 끝난 회차만 비교에 넣는다 (분석 중·실패는 점수가 없음)
    public CompareView getCompare(Long proposalId) {
        if (!proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
        List<Attempt> doneAttempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId)
                .stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE)
                .toList();
        return compareAssembler.assemble(doneAttempts);
    }
}
