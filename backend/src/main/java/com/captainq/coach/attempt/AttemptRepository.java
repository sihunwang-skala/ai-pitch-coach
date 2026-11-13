package com.captainq.coach.attempt;

import org.springframework.data.jpa.repository.JpaRepository;

// 회차 저장소 — 조회 메서드(직전 회차 찾기)는 인서님 담당
public interface AttemptRepository extends JpaRepository<Attempt, Long> {

}
