package com.captainq.coach.proposal;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;

public interface ProposalRepository extends JpaRepository<Proposal, Long> {
    List<Proposal> findAllByOrderByUpdatedAtDesc(); //수정 최신순 전체 제안 조회

    // ── 엔진 발표 건 번호 저장 (EngineProjectLinker) ──
    // 엔티티를 읽고 고치는 대신 "조건에 맞을 때만 바꾸는" 쿼리 한 줄: 분석 시작이 동시에 두 번 와도 번호가 하나만 남게.
    // 돌려주는 값 = 바뀐 줄 수 (1이면 내가 저장함, 0이면 다른 요청이 먼저 바꿈)

    // 아직 번호가 없을 때만 저장
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineProjectId = :engineProjectId where p.id = :proposalId and p.engineProjectId is null")
    int linkEngineProjectIfAbsent(@Param("proposalId") Long proposalId, @Param("engineProjectId") String engineProjectId);

    // 엔진에서 사라진 예전 번호일 때만 새 번호로 바꿈
    @Modifying(clearAutomatically = true)
    @Query("update Proposal p set p.engineProjectId = :engineProjectId where p.id = :proposalId and p.engineProjectId = :staleEngineProjectId")
    int replaceEngineProject(@Param("proposalId") Long proposalId, @Param("staleEngineProjectId") String staleEngineProjectId,
                             @Param("engineProjectId") String engineProjectId);
}
