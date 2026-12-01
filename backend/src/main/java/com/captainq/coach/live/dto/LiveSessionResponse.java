package com.captainq.coach.live.dto;

// 녹화 시작 응답. liveId로 조각을 보내고, 분석 올릴 때 timeline.live_caption.live_id에 그대로 넣음
public record LiveSessionResponse(String liveId) {
}
