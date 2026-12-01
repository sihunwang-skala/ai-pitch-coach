package com.captainq.coach.qa;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface QaQuestionRepository extends JpaRepository<QaQuestion, Long> {

    // 제안 하나의 질문 목록, 화면 순서대로. 없으면 빈 리스트
    List<QaQuestion> findAllByProposalIdOrderByOrderNoAsc(Long proposalId);

    // 목록을 통째로 바꿀 때, 제안을 지울 때 (FK 때문에 제안보다 먼저)
    void deleteAllByProposalId(Long proposalId);
}
