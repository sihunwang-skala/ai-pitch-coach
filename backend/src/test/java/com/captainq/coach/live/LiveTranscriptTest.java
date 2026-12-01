package com.captainq.coach.live;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

// 녹화 중 조각 이어 붙이기 — 엔진 splice_words와 같은 규칙으로 "확정된 글"을 가림
class LiveTranscriptTest {

    private static LiveWord w(String word, double start, double end) {
        return new LiveWord(word, start, end);
    }

    @Test
    void 첫_조각은_모두_대기() { // 다음 조각이 끝부분을 고칠 수 있어서
        LiveTranscript.Spliced spliced = LiveTranscript.splice(List.of(), null,
                List.of(w("안녕하세요", 0.2, 0.9), w("발표를", 1.0, 1.4)), 0);

        assertThat(spliced.confirmed()).isEmpty();
        assertThat(spliced.pending()).hasSize(2);
    }

    @Test
    void 겹친_곳은_뒤_조각_단어를_쓰고_앞_조각_나머지는_확정() {
        // 앞 조각 0~20초, 새 조각 17.5~40초 (겹침 2.5초, 새 조각 앞 0.5초는 버림 → 18초부터)
        List<LiveWord> pending = List.of(w("오늘", 1.0, 1.5), w("시작하겠", 18.6, 19.2), w("습니다", 19.2, 19.8));
        List<LiveWord> incoming = List.of(w("하겠", 17.6, 17.9), w("시작하겠습니다", 18.5, 19.8), w("먼저", 20.5, 21.0));

        LiveTranscript.Spliced spliced = LiveTranscript.splice(pending, 20.0, incoming, 17.5);

        assertThat(LiveTranscript.text(spliced.confirmed())).isEqualTo("오늘"); // 겹친 곳 앞 조각 단어는 뒤 조각으로 바뀜
        assertThat(LiveTranscript.text(spliced.pending())).isEqualTo("시작하겠습니다 먼저"); // 0.5초 안의 "하겠"은 버림
    }

    @Test
    void 뒤_조각이_겹친_곳을_비워_두면_앞_조각_단어를_남김() { // Whisper가 조각 앞부분을 건너뛸 때
        List<LiveWord> pending = List.of(w("예산은", 18.2, 18.8), w("삼십억", 18.9, 19.6));
        List<LiveWord> incoming = List.of(w("입니다", 20.1, 20.6));

        LiveTranscript.Spliced spliced = LiveTranscript.splice(pending, 20.0, incoming, 17.5);

        assertThat(LiveTranscript.text(spliced.confirmed())).isEqualTo("예산은 삼십억");
        assertThat(LiveTranscript.text(spliced.pending())).isEqualTo("입니다");
    }

    @Test
    void 겹치지_않으면_앞_조각은_통째로_확정() { // 긴 멈춤 뒤 새 조각
        LiveTranscript.Spliced spliced = LiveTranscript.splice(List.of(w("끝", 10.0, 10.4)), 11.0,
                List.of(w("다음", 15.0, 15.5)), 15.0);

        assertThat(LiveTranscript.text(spliced.confirmed())).isEqualTo("끝");
        assertThat(LiveTranscript.text(spliced.pending())).isEqualTo("다음");
    }

    @Test
    void 글은_빈_단어를_빼고_띄어쓰기_하나로() {
        assertThat(LiveTranscript.text(List.of(w(" 안녕 ", 0, 1), w("", 1, 2), w("하세요", 2, 3)))).isEqualTo("안녕 하세요");
    }
}
