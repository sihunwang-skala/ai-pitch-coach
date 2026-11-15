package com.captainq.coach.attempt;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

// 회차 저장소 — 조회 메서드(직전 회차 찾기)는 인서님 담당
public interface AttemptRepository extends JpaRepository<Attempt, Long> {

    // 제안 하나의 회차 전체, 회차 번호 오름차순. 회차 비교와 직전 회차 찾기가 같이 씀.
    // 한 제안의 회차는 많아도 수십 개라 한 번에 읽고 메모리에서 거르는 쪽이 쿼리를 늘리지 않음
    List<Attempt> findAllByProposalIdOrderByAttemptNoAsc(Long proposalId);
}
