package com.captainq.coach.live;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface QaReportRepository extends JpaRepository<QaReport, Long> {

    Optional<QaReport> findByProposalIdAndTalkIdAndPractice(Long proposalId, String talkId, int practice);

    // 그 발표(talk)의 마지막 연습 리포트 — 회차 비교가 회차마다 하나씩 씀
    Optional<QaReport> findFirstByProposalIdAndTalkIdOrderByPracticeDesc(Long proposalId, String talkId);

    // 질의응답 연습을 한 번이라도 끝내고 리포트를 받았는지 (제안 홈 ④ 완료)
    boolean existsByProposalId(Long proposalId);

    // 리포트 탭의 연습 고르기: 최근 것부터 30개까지
    List<QaReport> findTop30ByProposalIdOrderByIdDesc(Long proposalId);

    // 고른 연습의 리포트. 다른 제안의 번호면 빈 값
    Optional<QaReport> findByIdAndProposalId(Long id, Long proposalId);

    // 가장 최근에 처음 받은 리포트 (줄 번호 순서 = 받은 순서)
    Optional<QaReport> findFirstByProposalIdOrderByIdDesc(Long proposalId);
}
