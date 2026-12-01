package com.captainq.coach.live;

import java.util.ArrayList;
import java.util.List;

/**
 * 녹화 중 조각을 이어 붙여 "확정된 글"을 가려냄 — 엔진 analysis/audio.py splice_words와 같은 규칙 (구현기록 56).
 * 조각은 앞 조각 끝을 2.5초쯤 겹쳐서 옴. 겹친 곳은 뒤 조각 단어를 씀(뒤 조각이 문맥을 더 보고 받아 적어서 더 맞음).
 * 그래서 마지막 조각의 단어는 다음 조각이 고칠 수 있어 "대기"로 두고, 다음 조각이 오면 그 앞 단어들을 확정함.
 * 다음 조각은 이번 조각의 끝부분만 겹치므로(조각은 15~30초), 대기에서 확정으로 넘어간 단어는 다시 바뀌지 않음.
 * 녹화가 끝나면 대기 단어도 모두 확정 (end).
 */
public final class LiveTranscript {

    private LiveTranscript() {
    }

    // 새 조각을 받은 뒤: 이번에 확정된 단어와 다음 조각을 기다리는 단어
    public record Spliced(List<LiveWord> confirmed, List<LiveWord> pending) {
    }

    /**
     * pending = 앞 조각에서 대기 중인 단어, previousEnd = 앞 조각이 끝난 시각(첫 조각이면 null),
     * incoming = 새 조각(start초부터)의 단어
     */
    public static Spliced splice(List<LiveWord> pending, Double previousEnd, List<LiveWord> incoming, double start) {
        if (previousEnd == null || start >= previousEnd) { // 겹치지 않음: 앞 조각 단어는 그대로 확정
            return new Spliced(List.copyOf(pending), List.copyOf(incoming));
        }
        // 새 조각의 맨 앞 0.5초는 말이 잘려 들어왔을 수 있어 쓰지 않음 (겹친 길이가 1초보다 짧으면 그 절반) — 엔진과 같음
        double cut = start + Math.min(0.5, (previousEnd - start) / 2);
        List<LiveWord> fresh = incoming.stream().filter(word -> word.mid() >= cut).toList();
        // 겹친 곳에서 새 조각이 같은 때를 받아 적었으면 새 조각 단어를 씀. 새 조각이 그때를 비워 뒀으면 앞 조각 단어를 남김
        List<LiveWord> kept = new ArrayList<>();
        for (LiveWord word : pending) {
            if (fresh.stream().noneMatch(word::overlaps)) {
                kept.add(word);
            }
        }
        return new Spliced(kept, fresh);
    }

    // 단어들을 글 한 줄로 (단어 사이 띄어쓰기 하나)
    public static String text(List<LiveWord> words) {
        StringBuilder text = new StringBuilder();
        for (LiveWord word : words) {
            String trimmed = word.word() == null ? "" : word.word().strip();
            if (trimmed.isEmpty()) {
                continue;
            }
            if (!text.isEmpty()) {
                text.append(' ');
            }
            text.append(trimmed);
        }
        return text.toString();
    }
}
