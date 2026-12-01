package com.captainq.coach.live;

// 실시간 받아쓰기 단어 하나 (엔진 /api/live/transcribe의 words[] 한 칸). 시각은 녹화 시작부터 초
public record LiveWord(String word, double start, double end) {

    double mid() {
        return (start + end) / 2;
    }

    boolean overlaps(LiveWord other) {
        return Math.min(end, other.end) - Math.max(start, other.start) > 0;
    }
}
