package com.captainq.coach.live;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface QaReportRepository extends JpaRepository<QaReport, Long> {

    Optional<QaReport> findByProposalIdAndTalkIdAndPractice(Long proposalId, String talkId, int practice);

    // 질의응답 연습을 한 번이라도 끝내고 리포트를 받았는지 (제안 홈 ④ 완료)
    boolean existsByProposalId(Long proposalId);

    // 가장 최근에 처음 받은 리포트 (줄 번호 순서 = 받은 순서)
    Optional<QaReport> findFirstByProposalIdOrderByIdDesc(Long proposalId);
}
