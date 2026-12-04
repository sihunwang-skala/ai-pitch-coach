package com.captainq.coach.attempt;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDateTime;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

// 회차 저장소 — 조회 메서드(직전 회차 찾기)는 인서님 담당
public interface AttemptRepository extends JpaRepository<Attempt, Long> {

    // 제안 하나의 회차 전체, 회차 번호 오름차순. 회차 비교와 직전 회차 찾기가 같이 씀.
    // 한 제안의 회차는 많아도 수십 개라 한 번에 읽고 메모리에서 거르는 쪽이 쿼리를 늘리지 않음
    List<Attempt> findAllByProposalIdOrderByAttemptNoAsc(Long proposalId);

    boolean existsByIdAndProposalIdAndStatus(Long id, Long proposalId, AttemptStatus status);

    boolean existsByIdAndProposalIdAndStatusIn(Long id, Long proposalId, Collection<AttemptStatus> statuses);

    // 이미 가져온 엔진 리포트인지 (같은 리포트를 두 번 가져오지 않게)
    boolean existsByEngineReportId(String engineReportId);

    // 제안의 마지막 회차 — 다음 회차 번호 = 이 번호 + 1
    Optional<Attempt> findTopByProposalIdOrderByAttemptNoDesc(Long proposalId);

    // 제안을 지울 때 그 제안의 회차 줄을 지움 (FK 때문에 제안보다 먼저, 영상 줄보다는 나중에). 영상 파일은 ProposalService가 커밋 뒤에 지움
    void deleteAllByProposalId(Long proposalId);

    // 이번 목록 페이지의 후보 중 이미 가져온 리포트만 조회한다.
    @Query("select a.engineReportId from Attempt a where a.proposal.engineProjectId = :projectId and a.engineReportId in :reportIds")
    List<String> findImportedReportIds(@Param("projectId") String projectId,
                                       @Param("reportIds") Collection<String> reportIds);

    // 분석 중인 회차 전체 — 화면이 닫혀도 서버가 주기적으로 엔진 진행을 확인하려고 (AnalysisStatusPoller)
    List<Attempt> findAllByStatus(AttemptStatus status);

    // 분석 시작 요청을 한 줄로 세움 (트랜잭션이 끝나면 저절로 풀리는 PostgreSQL 잠금).
    // 왜: 진행 중인 분석 수를 세고 선점하는 사이에 다른 회차 요청이 끼어들면 둘 다 "1건이라 괜찮음"으로 보고 3건이 됨
    // pg_advisory_xact_lock은 반환 타입이 void라 바로 SELECT하면 Hibernate가 못 읽어서 바깥에서 1을 고름
    @Query(value = "SELECT 1 FROM (SELECT pg_advisory_xact_lock(:key)) AS locked", nativeQuery = true)
    Integer lockAnalysisStart(@Param("key") long key);

    // 진행 중인 분석 수 = 분석 중 + 엔진을 부르려고 선점한 올리는 중 회차 (선점이 since보다 최근인 것만)
    @Query("select count(a) from Attempt a where a.status = :analyzing"
            + " or (a.status = :uploading and a.analysisClaimedAt > :since)")
    long countAnalysesInFlight(@Param("analyzing") AttemptStatus analyzing, @Param("uploading") AttemptStatus uploading,
                               @Param("since") LocalDateTime since);

    // 한 사용자(제안 주인)의 진행 중인 분석 수 — 위와 같은 규칙을 그 사용자의 제안에만
    @Query("select count(a) from Attempt a where a.proposal.ownerId = :ownerId and (a.status = :analyzing"
            + " or (a.status = :uploading and a.analysisClaimedAt > :since))")
    long countAnalysesInFlightByOwner(@Param("ownerId") Long ownerId, @Param("analyzing") AttemptStatus analyzing,
                                      @Param("uploading") AttemptStatus uploading, @Param("since") LocalDateTime since);

    // 지금 선점 중인 회차 수 (선점이 since보다 최근인 것만) — 아직 접수 전이라 하루 한도를 셀 때 더함
    @Query("select count(a) from Attempt a where a.status = :uploading and a.analysisClaimedAt > :since")
    long countFreshClaims(@Param("uploading") AttemptStatus uploading, @Param("since") LocalDateTime since);

    @Query("select count(a) from Attempt a where a.proposal.ownerId = :owner "
            + "and a.status = :status and a.analysisClaimedAt > :since")
    long countFreshClaimsByOwner(@Param("owner") Long owner, @Param("status") AttemptStatus status,
                                 @Param("since") LocalDateTime since);

    // 줄을 잠그고 읽음 (select ... for update) — 화면 확인과 서버 주기 확인이 동시에 저장하려 해도 한쪽씩 차례로
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select a from Attempt a where a.id = :id")
    Optional<Attempt> findByIdForUpdate(@Param("id") Long id);
}
