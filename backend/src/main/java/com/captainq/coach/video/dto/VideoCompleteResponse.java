package com.captainq.coach.video.dto;

import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoStatus;

// 업로드 완료 응답 — 서버가 저장소에서 실제로 확인한 결과
public record VideoCompleteResponse(Long videoId, VideoStatus status, Long sizeBytes) {

    public static VideoCompleteResponse from(Video video) {
        return new VideoCompleteResponse(video.getId(), video.getStatus(), video.getUploadedSizeBytes());
    }
}
