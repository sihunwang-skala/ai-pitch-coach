package com.captainq.coach.live;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Optional;

public interface QaReportRepository extends JpaRepository<QaReport, Long> {

    Optional<QaReport> findByProposalIdAndTalkIdAndPractice(Long proposalId, String talkId, int practice);

    // 그 발표(talk)의 마지막 연습 리포트 — 회차 비교가 회차마다 하나씩 씀
    Optional<QaReport> findFirstByProposalIdAndTalkIdOrderByPracticeDesc(Long proposalId, String talkId);

    // 질의응답 연습을 한 번이라도 끝내고 리포트를 받았는지 (제안 홈 ④ 완료)
    boolean existsByProposalId(Long proposalId);

    // 뒤늦게 과거 연습을 열어도 최신 결과가 되지 않게 종료 시각 순. #196 이전 자료에는 최초 저장 시각을 쓴다.
    @Query(value = """
            SELECT * FROM qa_report WHERE proposal_id = :proposalId
            ORDER BY COALESCE(
                JSON_VALUE(report_json, '$.practiced_at' RETURNING timestamptz NULL ON ERROR),
                created_at AT TIME ZONE 'Asia/Seoul'
            ) DESC, practice DESC, id DESC
            LIMIT 1
            """, nativeQuery = true)
    Optional<QaReport> findLatestPractice(@Param("proposalId") Long proposalId);
}
