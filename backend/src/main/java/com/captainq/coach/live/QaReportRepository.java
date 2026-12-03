package com.captainq.coach.live;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface QaReportRepository extends JpaRepository<QaReport, Long> {

    Optional<QaReport> findByProposalIdAndTalkIdAndPractice(Long proposalId, String talkId, int practice);

    // 그 발표(talk)의 마지막 연습 리포트 — 회차 비교가 회차마다 하나씩 씀
    Optional<QaReport> findFirstByProposalIdAndTalkIdOrderByPracticeDesc(Long proposalId, String talkId);

    // 질의응답 연습을 한 번이라도 끝내고 리포트를 받았는지 (제안 홈 ④ 완료)
    boolean existsByProposalId(Long proposalId);

    // 저장한 연습 리포트 수 (연습 고르기의 'N회차')
    long countByProposalId(Long proposalId);

    // 고른 연습의 리포트. 다른 제안의 번호면 빈 값
    Optional<QaReport> findByIdAndProposalId(Long id, Long proposalId);

    // 뒤늦게 과거 연습을 열어도 최신 결과가 되지 않게 종료 시각 순. #196 이전 자료에는 최초 저장 시각을 쓴다.
    String PRACTICES_BY_END_TIME = """
            SELECT * FROM qa_report WHERE proposal_id = :proposalId
            ORDER BY COALESCE(
                JSON_VALUE(report_json, '$.practiced_at' RETURNING timestamptz NULL ON ERROR),
                created_at AT TIME ZONE 'Asia/Seoul'
            ) DESC, practice DESC, id DESC
            """;

    @Query(value = PRACTICES_BY_END_TIME + "LIMIT 1", nativeQuery = true)
    Optional<QaReport> findLatestPractice(@Param("proposalId") Long proposalId);

    @Query(value = PRACTICES_BY_END_TIME + "LIMIT 30", nativeQuery = true)
    List<QaReport> findRecentPractices(@Param("proposalId") Long proposalId);

    // 리포트를 받은 발표 번호(talk_id) 전부 — 제안을 지울 때 Q&A 쪽 발표도 지우려고 (받아쓰기 세션 번호와 같지만 혹시 빠진 것까지)
    @Query("select distinct r.talkId from QaReport r where r.proposal.id = :proposalId")
    List<String> findTalkIdsByProposalId(@Param("proposalId") Long proposalId);
}
