package com.captainq.coach.engine.dto;

import java.util.List;
import java.util.Map;

// 엔진 POST /api/live/transcribe 응답: 이 조각에서 받아 적은 단어와 걸린 시간(ms). 단어는 엔진 세션에 쌓여서 백엔드는 수만 봄
public record EngineLiveTranscript(List<Map<String, Object>> words, Long ms) {
}
