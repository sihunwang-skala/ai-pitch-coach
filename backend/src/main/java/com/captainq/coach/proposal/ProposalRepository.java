package com.captainq.coach.proposal;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Optional;

public interface ProposalRepository extends JpaRepository<Proposal, Long> {
    List<Proposal> findAllByOrderByUpdatedAtDesc(); //수정 최신순 전체 제안 조회 (로그인 강제 전, 로그인 안 한 요청만)

    List<Proposal> findAllByOwnerIdOrderByUpdatedAtDesc(Long ownerId); // 내 제안만 수정 최신순

    boolean existsByIdAndOwnerId(Long id, Long ownerId);

    // 주인 없는 제안(로그인 전에 만든 것)을 한 계정에게 줌 (DemoAccountSeeder). 바뀐 줄 수
    @Transactional // 서버 켤 때 트랜잭션 없이 부름
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.ownerId = :ownerId where p.ownerId is null")
    int assignOwnerToUnowned(@Param("ownerId") Long ownerId);

    // 줄을 잠그고 읽음 (select ... for update) — 질의응답 질문 목록을 통째로 바꾸는 요청이 동시에 와도 한쪽씩 차례로 (QaQuestionService)
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select p from Proposal p where p.id = :id")
    Optional<Proposal> findByIdForUpdate(@Param("id") Long id);

    // ── 엔진 발표 건 번호 저장 (EngineProjectLinker) ──
    // 엔티티를 읽고 고치는 대신 "조건에 맞을 때만 바꾸는" 쿼리 한 줄: 분석 시작이 동시에 두 번 와도 번호가 하나만 남게.
    // 돌려주는 값 = 바뀐 줄 수 (1이면 내가 저장함, 0이면 다른 요청이 먼저 바꿈)

    // 아직 번호가 없을 때만 저장
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineProjectId = :engineProjectId where p.id = :proposalId and p.engineProjectId is null")
    int linkEngineProjectIfAbsent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId);

    // 엔진에서 사라진 예전 번호일 때만 새 번호로 바꿈. 새 발표 건에는 발표 자료·RFP·제안서가 없으니 보낸 버전도 모두 비움
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineProjectId = :engineProjectId, p.engineSlidesVersion = null,"
            + " p.engineRfpVersion = null, p.engineProposalDocVersion = null"
            + " where p.id = :proposalId and p.engineProjectId = :staleEngineProjectId")
    int replaceEngineProject(@Param("proposalId") Long proposalId, @Param("staleEngineProjectId") String staleEngineProjectId,
                             @Param("engineProjectId") String engineProjectId);

    /**
     * 엔진 발표 건에 보낸 발표 자료 버전을 남김 (null = 지운 문서를 엔진에서 비웠음).
     * 남기지 않는 경우 (0줄):
     * - 그 사이 발표 건 번호가 바뀜(다른 요청이 새로 만듦) → 다음 분석 때 새 발표 건에 다시 보냄
     * - 그 사이 기록이 바뀜(expected와 다름) — 보내는 중에 문서가 지워져 0이 됨 등. 덮으면 지운 표시가 사라져
     *   다시 올린 같은 번호를 "이미 보냄"으로 보고 안 보냄 (#149 인서 님). 안 남기면 다음 분석 때 다시 맞춤
     * coalesce(…, -1): null끼리도 같다고 보려고 (버전은 0 이상)
     */
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineSlidesVersion = :version where p.id = :proposalId and p.engineProjectId = :engineProjectId"
            + " and coalesce(p.engineSlidesVersion, -1) = coalesce(:expected, -1)")
    int markEngineSlidesSent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId,
                             @Param("expected") Integer expected, @Param("version") Integer version);

    // RFP·제안서를 글로 보낸 버전을 남김 (markEngineSlidesSent와 같은 조건)
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineRfpVersion = :version where p.id = :proposalId and p.engineProjectId = :engineProjectId"
            + " and coalesce(p.engineRfpVersion, -1) = coalesce(:expected, -1)")
    int markEngineRfpSent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId,
                          @Param("expected") Integer expected, @Param("version") Integer version);

    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineProposalDocVersion = :version where p.id = :proposalId and p.engineProjectId = :engineProjectId"
            + " and coalesce(p.engineProposalDocVersion, -1) = coalesce(:expected, -1)")
    int markEngineProposalDocSent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId,
                                  @Param("expected") Integer expected, @Param("version") Integer version);

    /**
     * 문서를 지움: 엔진 발표 건이 있으면 그 종류의 보낸 버전을 0으로 = "엔진에 지운 문서가 남아 있을 수 있음".
     * 보낸 기록이 없어도 0: 지우는 순간 엔진에 보내는 중이었을 수 있어서 (#149 인서 님). 안 보냈으면 다음 분석 때 비우기만 한 번 더 함.
     * 0은 실제 버전(1부터)과 겹치지 않아서, 지운 뒤 다시 올린 v1도 "아직 안 보낸 버전"으로 보고 보냄.
     * 이 칸만 바꾸는 쿼리 — 제안 엔티티를 고쳐 저장하면 그 사이 다른 요청이 바꾼 칸(발표 건 번호 등)을 예전 값으로 덮을 수 있음
     */
    @Modifying(flushAutomatically = true, clearAutomatically = true)
    @Query("update Proposal p set p.engineSlidesVersion = 0 where p.id = :proposalId and p.engineProjectId is not null")
    int markEngineSlidesRemoved(@Param("proposalId") Long proposalId);

    @Modifying(flushAutomatically = true, clearAutomatically = true)
    @Query("update Proposal p set p.engineRfpVersion = 0 where p.id = :proposalId and p.engineProjectId is not null")
    int markEngineRfpRemoved(@Param("proposalId") Long proposalId);

    @Modifying(flushAutomatically = true, clearAutomatically = true)
    @Query("update Proposal p set p.engineProposalDocVersion = 0 where p.id = :proposalId and p.engineProjectId is not null")
    int markEngineProposalDocRemoved(@Param("proposalId") Long proposalId);
}
