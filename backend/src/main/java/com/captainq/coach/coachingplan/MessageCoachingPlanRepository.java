package com.captainq.coach.coachingplan;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;

import java.util.List;
import java.util.Optional;

public interface MessageCoachingPlanRepository extends JpaRepository<MessageCoachingPlan, Long> {

    Optional<MessageCoachingPlan> findByProposalIdAndMessageId(Long proposalId, String messageId);

    // 선택 저장 — 같은 메시지를 동시에 두 번 저장해도 한쪽씩 (판본 확인과 저장 사이에 끼어들지 않게)
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select p from MessageCoachingPlan p where p.proposal.id = :proposalId and p.messageId = :messageId")
    Optional<MessageCoachingPlan> findForUpdate(Long proposalId, String messageId);

    // 회차를 만들 때 스냅샷할 후보 — 사전 코칭을 한 번이라도 연 메시지 전부 (고른 것 + 근거만 있는 것)
    List<MessageCoachingPlan> findAllByProposalIdOrderByMessageIdAsc(Long proposalId);
}
