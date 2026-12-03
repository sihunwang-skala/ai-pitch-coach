package com.captainq.coach.live;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface LiveSessionRepository extends JpaRepository<LiveSession, Long> {

    // Serialize reservations across all proposals owned by one account, including on multiple app instances.
    @Query(value = "select id from users where id = :owner for update", nativeQuery = true)
    Long lockOwner(@Param("owner") Long owner);

    long countByProposalOwnerIdAndExternalAiConsentedAtAfter(Long owner, java.time.LocalDateTime since);
    long countByProposalOwnerIdAndEndedAtIsNullAndExternalAiConsentedAtAfter(Long owner, java.time.LocalDateTime since);

    Optional<LiveSession> findByEngineLiveId(String engineLiveId);

    // 조각을 저장할 때 줄을 잠금: 조각 요청이 겹쳐도 대기 단어를 하나씩 이어 붙이게
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select s from LiveSession s where s.engineLiveId = :engineLiveId")
    Optional<LiveSession> findByEngineLiveIdForUpdate(@Param("engineLiveId") String engineLiveId);

    Optional<LiveSession> findFirstByAttemptIdOrderByIdDesc(Long attemptId);

    // 제안의 받아쓰기 세션 번호 전부 = Q&A 서버의 발표 번호(talk_id). 제안을 지울 때 Q&A 쪽 발표도 지우려고
    @Query("select s.engineLiveId from LiveSession s where s.proposal.id = :proposalId")
    List<String> findEngineLiveIdsByProposalId(@Param("proposalId") Long proposalId);
}
