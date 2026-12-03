// src/lib/liveMetrics/words.ts — 녹화 중 받아 적은 단어를 이어 붙이고 채움말(음·어…)을 셈
// 이어 붙이기는 엔진 analysis/audio.py splice_words, 채움말 판정은 is_filler·FILLERS와 같은 규칙 — 바꿀 땐 엔진 쪽과 같이
import type { LiveWord } from '@/types/api';

export const FILLERS = new Set(['음', '어', '아', '에', '으', '흠', '음음', '어어']);
const WORD_PUNCT = /[\s.,?!…·~\-"'“”‘’()[\]:;]/g;

// 띄어쓰기와 말 사이 문장부호만 떼고 봄 ('음,'·'어...'는 채움말, '%에'는 아님)
export function isFiller(word: string): boolean {
  return FILLERS.has(word.replace(WORD_PUNCT, ''));
}

export function countFillers(words: readonly LiveWord[]): number {
  return words.filter((w) => isFiller(w.word)).length;
}

const normalize = (word: string) =>
  word
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]/gu, '');
const mid = (w: LiveWord) => (w.start + w.end) / 2;
const overlaps = (a: LiveWord, b: LiveWord) =>
  Math.min(a.end, b.end) - Math.max(a.start, b.start) > 0;

// 새 조각(start~end초)의 단어를 지금까지 단어에 이어 붙임. prevEnd = 앞 조각이 끝난 초(처음이면 null)
//  - 겹치지 않으면: 낱말·시각이 같은 것만 걸러 합침
//  - 앞 조각 끝을 겹쳐 받았으면: 같은 때를 받아 적은 곳은 뒤 조각 단어를 씀. 뒤 조각이 비워 둔 때는 앞 조각 단어를 둠
//    새 조각 맨 앞 0.5초(겹친 길이가 1초보다 짧으면 그 절반)는 말이 잘려 들어왔을 수 있어 쓰지 않음
export function spliceWords(
  existing: readonly LiveWord[],
  incoming: readonly LiveWord[],
  start: number,
  prevEnd: number | null,
): LiveWord[] {
  const byStart = (a: LiveWord, b: LiveWord) => a.start - b.start;
  if (prevEnd === null || start >= prevEnd) {
    const added = incoming.filter(
      (w) =>
        !existing.some(
          (p) =>
            normalize(p.word) === normalize(w.word) &&
            overlaps(p, w) &&
            Math.abs(mid(p) - mid(w)) < 0.35,
        ),
    );
    return [...existing, ...added].sort(byStart);
  }
  const cut = start + Math.min(0.5, (prevEnd - start) / 2);
  const fresh = incoming.filter((w) => mid(w) >= cut);
  const kept = existing.filter((p) => !fresh.some((w) => overlaps(p, w)));
  return [...kept, ...fresh].sort(byStart);
}
