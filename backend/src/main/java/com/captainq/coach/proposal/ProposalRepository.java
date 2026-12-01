package com.captainq.coach.proposal;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface ProposalRepository extends JpaRepository<Proposal, Long> {
    List<Proposal> findAllByOrderByUpdatedAtDesc(); //수정 최신순 전체 제안 조회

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

    // 엔진 발표 건에 보낸 발표 자료 버전을 남김 (null = 지운 문서를 엔진에서 비웠음). 그 사이 발표 건 번호가 바뀌었으면(다른 요청이 새로 만듦) 남기지 않음 → 다음 분석 때 새 발표 건에 다시 보냄
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineSlidesVersion = :version where p.id = :proposalId and p.engineProjectId = :engineProjectId")
    int markEngineSlidesSent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId,
                             @Param("version") Integer version);

    // RFP·제안서를 글로 보낸 버전을 남김 (markEngineSlidesSent와 같은 조건)
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineRfpVersion = :version where p.id = :proposalId and p.engineProjectId = :engineProjectId")
    int markEngineRfpSent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId,
                          @Param("version") Integer version);

    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineProposalDocVersion = :version where p.id = :proposalId and p.engineProjectId = :engineProjectId")
    int markEngineProposalDocSent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId,
                                  @Param("version") Integer version);
}
