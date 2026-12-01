package com.captainq.coach.live;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Optional;

public interface LiveSessionRepository extends JpaRepository<LiveSession, Long> {

    Optional<LiveSession> findByEngineLiveId(String engineLiveId);

    // 조각을 저장할 때 줄을 잠금: 조각 요청이 겹쳐도 대기 단어를 하나씩 이어 붙이게
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select s from LiveSession s where s.engineLiveId = :engineLiveId")
    Optional<LiveSession> findByEngineLiveIdForUpdate(@Param("engineLiveId") String engineLiveId);

    Optional<LiveSession> findFirstByAttemptIdOrderByIdDesc(Long attemptId);
}
