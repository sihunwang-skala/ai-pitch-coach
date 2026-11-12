package com.captainq.coach.proposal;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface ProposalRepository extends JpaRepository<Proposal, Long> {
    List<Proposal> findAllByOrderByUpdatedAtDesc(); //수정 최신순 전체 제안 조회
}
