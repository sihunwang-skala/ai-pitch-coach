package com.captainq.coach.coachingplan;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface AttemptCoachingPlanRepository extends JpaRepository<AttemptCoachingPlan, Long> {

    List<AttemptCoachingPlan> findAllByAttemptIdOrderByIdAsc(Long attemptId);
}
