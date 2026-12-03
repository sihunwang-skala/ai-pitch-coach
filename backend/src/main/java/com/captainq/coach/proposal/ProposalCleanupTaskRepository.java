package com.captainq.coach.proposal;

import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.repository.query.Param;

import java.time.LocalDateTime;
import java.util.List;

public interface ProposalCleanupTaskRepository extends JpaRepository<ProposalCleanupTask, Long> {

    // 다음 시도 시각 순서로 모든 작업을 재시도한다.
    @Query("select t.id from ProposalCleanupTask t where t.nextAttemptAt <= :now order by t.nextAttemptAt, t.id")
    List<Long> findDueIds(@Param("now") LocalDateTime now, Pageable pageable);

    @Modifying
    @Query(value = """
            INSERT INTO proposal_cleanup_receipt (task_id, proposal_id, kind, failed_attempts, created_at, completed_at)
            SELECT id, proposal_id, kind, attempts, created_at, :completedAt FROM proposal_cleanup_task WHERE id = :id
            ON CONFLICT (task_id) DO NOTHING
            """, nativeQuery = true)
    int recordCompletion(@Param("id") long id, @Param("completedAt") LocalDateTime completedAt);

    interface Backlog {
        long getPending();
        long getRepeatedFailures();
        LocalDateTime getOldest();
    }

    @Query(value = """
            SELECT count(*) AS pending, count(*) FILTER (WHERE attempts >= :threshold) AS "repeatedFailures",
                   min(created_at) AS oldest FROM proposal_cleanup_task
            """, nativeQuery = true)
    Backlog backlog(@Param("threshold") int threshold);

    List<ProposalCleanupTask> findAllByProposalId(Long proposalId);
}
