package com.captainq.coach.video;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDateTime;

import java.util.List;
import java.util.Optional;

public interface VideoRepository extends JpaRepository<Video, Long> {

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select v from Video v where v.id = :id")
    Optional<Video> findByIdForUpdate(@Param("id") Long id);

    Optional<Video> findTopByAttemptIdAndCreatedAtAfterOrderByIdDesc(Long attemptId, LocalDateTime cutoff);

    interface SavedRecording {
        Long getAttemptId();
        Long getVideoId();
    }

    @org.springframework.data.jpa.repository.Query("select v.attempt.id as attemptId, v.id as videoId from Video v "
            + "where v.attempt.proposal.id = :proposalId and v.attempt.status = com.captainq.coach.attempt.AttemptStatus.UPLOADING "
            + "and v.status = com.captainq.coach.video.VideoStatus.UPLOADED "
            + "order by case when v.timelineKey is null then 0 else 1 end, v.id")
    List<SavedRecording> savedRecordings(@org.springframework.data.repository.query.Param("proposalId") Long proposalId);

    // 회차마다 분석에 쓴 영상 (timeline이 붙은 것 중 가장 최근 — 리포트 영상 다시 보기와 같은 기준)
    // 제안 홈 '최근 연습' 썸네일에 첫 화면을 보여 주려고 회차 목록에 같이 줌 (12/4 인서 님)
    @Query("select v.attempt.id as attemptId, max(v.id) as videoId from Video v "
            + "where v.attempt.proposal.id = :proposalId and v.timelineKey is not null group by v.attempt.id")
    List<SavedRecording> analyzedVideos(@Param("proposalId") Long proposalId);

    // 회차 하나의 영상 전체 (회차 취소 때 같이 지우려고)
    List<Video> findAllByAttemptId(Long attemptId);

    // 제안 하나에 딸린 영상 전체 (제안 삭제 때 같이 지우려고). 영상 → 회차 → 제안 순으로 따라가서 찾음
    List<Video> findAllByAttemptProposalId(Long proposalId);

    // 이 회차에서 분석에 쓴 영상 (timeline이 붙은 것 중 가장 최근) — 영상 주소가 만료돼 다시 요청할 때 씀
    Optional<Video> findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(Long attemptId);
}
