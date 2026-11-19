package com.captainq.coach.video;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface VideoRepository extends JpaRepository<Video, Long> {

    // 회차 하나의 영상 전체 (회차 취소 때 같이 지우려고)
    List<Video> findAllByAttemptId(Long attemptId);

    // 이 회차에서 분석에 쓴 영상 (timeline이 붙은 것 중 가장 최근) — 영상 주소가 만료돼 다시 요청할 때 씀
    Optional<Video> findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(Long attemptId);
}
