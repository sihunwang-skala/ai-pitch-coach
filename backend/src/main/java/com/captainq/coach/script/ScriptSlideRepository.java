package com.captainq.coach.script;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface ScriptSlideRepository extends JpaRepository<ScriptSlide, Long> {

    // 제안 하나의 스크립트, 장 번호 순서대로. 없으면 빈 리스트
    List<ScriptSlide> findAllByProposalIdOrderBySlideNoAsc(Long proposalId);

    // 한 장. 없는 장 번호면 빈 Optional
    Optional<ScriptSlide> findByProposalIdAndSlideNo(Long proposalId, int slideNo);

    // 스크립트 줄을 이미 만들었는지
    boolean existsByProposalId(Long proposalId);

    // 제안을 지울 때 (FK 때문에 제안보다 먼저)
    void deleteAllByProposalId(Long proposalId);
}
