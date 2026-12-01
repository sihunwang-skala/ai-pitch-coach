package com.captainq.coach.engine.dto;

import com.captainq.coach.live.LiveWord;

import java.util.List;

// 엔진 POST /api/live/transcribe 응답: 받아 적은 단어(시각은 녹화 시작부터 초)와 걸린 시간(ms)
public record EngineLiveTranscript(List<LiveWord> words, Long ms) {
}
