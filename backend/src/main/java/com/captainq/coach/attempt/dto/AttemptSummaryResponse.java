package com.captainq.coach.attempt.dto;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptFailReason;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.attempt.VideoSource;

import java.time.LocalDateTime;
import java.util.List;

// 회차 목록의 한 줄 — 리포트의 회차 선택, 제안 홈의 회차별 막대·발표 시간 추이 (프론트 AttemptSummary)
public record AttemptSummaryResponse(
        Long attemptId,
        int attemptNo,
        AttemptStatus status,
        AttemptFailReason failReason,   // FAILED일 때만, 아니면 null
        VideoSource videoSource,        // UPLOAD·RECORDING·ENGINE. 감지 없이 올린 파일은 시선 지표가 없을 수 있음
        LocalDateTime rehearsedAt,      // 연습한 시각 (한국 시간)
        Double durationSec,             // 영상 길이(초). 분석이 끝나야 채워짐
        Double totalScore,              // 분석이 끝나야 채워짐
        String rubricVersion,           // 점수 비교는 같은 버전끼리만
        Long savedVideoId,
        List<String> totalItems,        // 총점에 들어간 항목 id. 같은 목록끼리만 총점을 이음 (리포트가 없으면 빈 목록)
        Long videoId                    // 분석에 쓴 영상 (리포트 영상 다시 보기와 같음). 엔진에서 가져온 회차·분석 전이면 null
) {
    public static AttemptSummaryResponse from(Attempt attempt, List<String> totalItems, Long savedVideoId,
                                              Long videoId) {
        return new AttemptSummaryResponse(attempt.getId(), attempt.getAttemptNo(), attempt.getStatus(),
                attempt.getFailReason(), attempt.getVideoSource(), attempt.getRehearsedAt(),
                attempt.getDurationSec(), attempt.getTotalScore(), attempt.getRubricVersion(), savedVideoId, totalItems,
                videoId);
    }
}
