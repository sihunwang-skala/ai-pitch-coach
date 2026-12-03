package com.captainq.coach.live.dto;

import java.util.List;

/**
 * 음성 조각 하나의 응답: 엔진이 이 조각에서 받아 적은 단어 (화면 실시간 지표의 채움말 세기에 씀, #15).
 * 시각은 녹화 시작부터 초. 앞 조각과 겹친 2.5초는 화면이 뒤 조각 단어로 바꿈 (엔진 splice_words와 같은 규칙)
 */
public record LiveChunkResponse(List<Word> words) {

    public record Word(String word, double start, double end) {
    }
}
