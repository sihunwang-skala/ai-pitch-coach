package com.captainq.coach.practice;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

public interface PracticeRepository extends JpaRepository<Practice, Long> {

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select p from Practice p where p.id = :id")
    Optional<Practice> findByIdForUpdate(@Param("id") Long id);

    List<Practice> findAllByAttemptIdAndMessageIdOrderByTryNoAsc(Long attemptId, String messageId);

    @Query("select coalesce(max(p.tryNo), 0) from Practice p where p.attempt.id = :attemptId and p.messageId = :messageId")
    int findLastTryNo(@Param("attemptId") Long attemptId, @Param("messageId") String messageId);

    long countByAttemptIdAndMessageIdAndStatus(Long attemptId, String messageId, PracticeStatus status);

    // 한 사람의 지금 분석 중인 부분 연습 (임대가 남은 것). 계정당 1건 (C6). 회차 분석 한도와 따로 셈
    @Query("select count(p) from Practice p where p.attempt.proposal.ownerId = :ownerId and p.id <> :exceptId"
            + " and p.status = com.captainq.coach.practice.PracticeStatus.ANALYZING and p.leaseUntil > :now")
    long countAnalyzingByOwner(@Param("ownerId") Long ownerId, @Param("exceptId") Long exceptId,
                               @Param("now") LocalDateTime now);

    // 사용자 단위 잠금 (pg_advisory_xact_lock(공간, 번호)). 같은 사람의 접수를 줄 세워 활성 1건을 지킴 — 회차 줄보다 먼저 잠금
    @Query(value = "SELECT 1 FROM (SELECT pg_advisory_xact_lock(:space, :key)) AS locked", nativeQuery = true)
    Integer lockOwner(@Param("space") int space, @Param("key") int key);

    // 제안 삭제 때 업로드 주소가 아직 살아 있을 수 있는 회차 (늦게 도착하는 녹음 폴더를 한 번 더 치움)
    @Query("select distinct p.attempt.id from Practice p where p.attempt.proposal.id = :proposalId"
            + " and (p.status = com.captainq.coach.practice.PracticeStatus.UPLOADING or p.updatedAt > :since)")
    List<Long> findAttemptIdsWithLiveUpload(@Param("proposalId") Long proposalId, @Param("since") LocalDateTime since);
}
