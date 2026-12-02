package com.captainq.coach.live;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface QaReviewStateRepository extends JpaRepository<QaReviewState, Long> {

    Optional<QaReviewState> findByProposalId(Long proposalId);
}
