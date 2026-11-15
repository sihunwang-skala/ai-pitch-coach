package com.captainq.coach.attempt;

import org.springframework.stereotype.Component;

import java.util.Comparator;
import java.util.List;
import java.util.Optional;

/**
 * 직전 회차 찾기 — 지금 회차와 "비교할 수 있는" 바로 앞 회차를 고른다.
 *
 * 비교 가능 조건
 *  - 분석이 끝난 회차만 (status == DONE)
 *  - 평가 기준이 같아야 함 (rubricVersion이 같음) — 기준이 다르면 점수를 나란히 둘 수 없음
 *  - attemptNo가 지금 회차보다 작은 것 중 가장 큰 것 (바로 앞)
 *  - 없으면 Optional.empty() (1회차이거나, 앞 회차가 다 실패했거나, 기준이 다른 경우)
 */
@Component
public class PreviousAttemptFinder {

    /**
     * @param current            기준이 되는 회차
     * @param attemptsOfProposal 같은 제안의 회차 전체 (AttemptRepository.findAllByProposalIdOrderByAttemptNoAsc 결과)
     */
    public Optional<Attempt> findPreviousComparable(Attempt current, List<Attempt> attemptsOfProposal) {
        String rubricVersion = current.getRubricVersion();
        if (rubricVersion == null) { // 지금 회차가 아직 분석 전이면 비교할 기준이 없음
            return Optional.empty();
        }
        return attemptsOfProposal.stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE)
                .filter(attempt -> attempt.getAttemptNo() < current.getAttemptNo())
                .filter(attempt -> rubricVersion.equals(attempt.getRubricVersion()))
                .max(Comparator.comparingInt(Attempt::getAttemptNo));
    }
}
