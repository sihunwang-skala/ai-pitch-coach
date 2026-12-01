package com.captainq.coach.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 엔진 GET /api/live/sessions/{liveId}/transcript 응답 (엔진 #154). 겹친 2.5초는 엔진이 정리함.
 * text = since 뒤로 새로 확정된 문장들 (final이면 남은 문장 모두), nextSince = 다음 호출의 since
 * missing = 받지 못한 구간, quiet = 받았는데 8초 넘게 단어가 없는 구간 ([[시작, 끝]] 초)
 */
public record EngineLiveText(
        String text,
        @JsonProperty("next_since") Double nextSince,
        @JsonProperty("received_until") Double receivedUntil, // 받은 음성의 끝(초) — 녹화 길이와 비교하면 끝부분이 빠졌는지 앎
        Integer chunks,
        List<List<Double>> missing,
        List<List<Double>> quiet,
        @JsonProperty("last_chunk_ms") Long lastChunkMs       // 마지막 조각 받아 적기에 걸린 시간 — 녹화 끝~최종 전사 시간 어림
) {
}
