import { describe, expect, it } from 'vitest';
import type { LiveWord } from '@/types/api';
import { countFillers, isFiller, spliceWords } from './words';

const w = (word: string, start: number, end = start + 0.4): LiveWord => ({ word, start, end });

describe('isFiller', () => {
  it('음·어는 문장부호가 붙어도 채움말, 숫자에 붙은 말은 아님', () => {
    expect(isFiller('음,')).toBe(true);
    expect(isFiller(' 어...')).toBe(true);
    expect(isFiller('%에')).toBe(false);
    expect(isFiller('음식')).toBe(false);
  });

  it('countFillers는 채움말 단어 수', () => {
    expect(countFillers([w('음', 0), w('오늘은', 1), w('어,', 2)])).toBe(2);
  });
});

describe('spliceWords', () => {
  it('겹치지 않는 조각은 그대로 이어 붙이고, 같은 때의 같은 낱말은 한 번만', () => {
    const first = spliceWords([], [w('오늘은', 0.5), w('음', 1.2)], 0, null);
    const next = spliceWords(first, [w('음', 1.25), w('발표를', 20.5)], 20, 18);
    expect(next.map((x) => x.word)).toEqual(['오늘은', '음', '발표를']);
  });

  it('겹친 곳은 뒤 조각 단어를 쓰고, 뒤 조각 맨 앞 0.5초는 버림', () => {
    // 앞 조각 0~20초, 뒤 조각은 17.5초부터 (2.5초 겹침)
    const existing = [w('보안', 16), w('인증을', 18.6), w('확보', 19.4)];
    const incoming = [
      w('잘린말', 17.5, 17.8),
      w('인증을', 18.65),
      w('확보하겠습니다.', 19.4, 20.2),
    ];
    const out = spliceWords(existing, incoming, 17.5, 20);
    expect(out.map((x) => x.word)).toEqual(['보안', '인증을', '확보하겠습니다.']);
  });

  it('뒤 조각이 비워 둔 때는 앞 조각 단어를 둠', () => {
    const existing = [w('어', 18), w('그래서', 19)];
    const out = spliceWords(existing, [w('그래서', 19.05)], 17.5, 20);
    expect(out.map((x) => x.word)).toEqual(['어', '그래서']);
  });
});
