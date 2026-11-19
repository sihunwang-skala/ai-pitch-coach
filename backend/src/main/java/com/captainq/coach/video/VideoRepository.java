package com.captainq.coach.video;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface VideoRepository extends JpaRepository<Video, Long> {

    // 회차 하나의 영상 전체 (회차 취소 때 같이 지우려고)
    List<Video> findAllByAttemptId(Long attemptId);

    // 제안 하나에 딸린 영상 전체 (제안 삭제 때 같이 지우려고). 영상 → 회차 → 제안 순으로 따라가서 찾음
    List<Video> findAllByAttemptProposalId(Long proposalId);
}
