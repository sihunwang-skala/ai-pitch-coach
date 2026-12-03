package com.captainq.coach.proposal;

import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDateTime;
import java.util.List;

public interface ProposalCleanupTaskRepository extends JpaRepository<ProposalCleanupTask, Long> {

    // 다시 시도할 때가 된 작업 (오래된 것부터). 횟수를 다 쓴 작업은 표에 남겨 두고 집지 않음 (사람이 확인)
    @Query("select t.id from ProposalCleanupTask t where t.attempts < :maxAttempts and t.nextAttemptAt <= :now order by t.id")
    List<Long> findDueIds(@Param("maxAttempts") int maxAttempts, @Param("now") LocalDateTime now, Pageable pageable);

    List<ProposalCleanupTask> findAllByProposalId(Long proposalId);
}
