package com.captainq.coach.live.dto;

import jakarta.validation.constraints.Min;

// 녹화 끝 요청 (본문은 선택). skippedChunks = 화면이 밀려서 보내지 못한 조각 수 (없으면 0)
public record LiveEndRequest(@Min(0) Integer skippedChunks) {

    public int skippedOrZero() {
        return skippedChunks == null ? 0 : skippedChunks;
    }
}
