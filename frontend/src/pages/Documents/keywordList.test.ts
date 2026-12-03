// 핵심 키워드 — AI 추천·다시 추천은 지금 줄을 그대로 두고 새 추천만 덧붙임
import { describe, expect, it, vi } from 'vitest';
import type { KeyMessage, KeyMessageSuggestion } from '@/types/api';
import {
  MAX_KEYWORDS,
  MAX_KEYWORD_LENGTH,
  MAX_WHY_LENGTH,
  hasNoRoomForSuggestions,
  nextKeywordSave,
  toKeywordList,
  withAdded,
  withRemoved,
  withSuggestions,
} from './keywordList';

function row(id: number, text: string, source: KeyMessage['source']): KeyMessage {
  return { id, text, source, why: source === 'AUTO' ? '근거' : null, slide: null };
}

function suggestion(text: string, why: string | null = '새 근거', slide: number | null = 3) {
  return { text, why, slide } satisfies KeyMessageSuggestion;
}

describe('withSuggestions', () => {
  it('다시 추천해도 예전 추천 줄·직접 추가한 줄은 그대로 두고 새 추천만 맨 아래에 덧붙임', () => {
    const current = [row(1, '직접 쓴 글', 'USER'), row(2, '예전 추천', 'AUTO')];
    const outcome = withSuggestions(current, [suggestion('새 추천')]);
    expect(outcome).toEqual({
      kind: 'save',
      items: [
        { text: '직접 쓴 글', source: 'USER', why: null, slide: null },
        { text: '예전 추천', source: 'AUTO', why: '근거', slide: null },
        { text: '새 추천', source: 'AUTO', why: '새 근거', slide: 3 },
      ],
    });
  });

  it('직접 추가한 글·예전 추천과 같은 후보, 후보끼리 겹친 것은 뺌 (앞뒤 빈칸 무시)', () => {
    const current = [row(1, '직접 쓴 글', 'USER'), row(2, '예전 추천', 'AUTO')];
    const outcome = withSuggestions(current, [
      suggestion(' 직접 쓴 글 '),
      suggestion('예전 추천'),
      suggestion('새 추천'),
      suggestion('새 추천 '),
    ]);
    expect(outcome.kind).toBe('save');
    if (outcome.kind !== 'save') return;
    expect(outcome.items.map((item) => item.text)).toEqual(['직접 쓴 글', '예전 추천', '새 추천']);
  });

  it('최대 개수까지만 덧붙임', () => {
    const current = Array.from({ length: MAX_KEYWORDS - 2 }, (_, index) =>
      row(index + 1, `있던 줄 ${index + 1}`, index % 2 === 0 ? 'USER' : 'AUTO'),
    );
    const outcome = withSuggestions(current, [
      suggestion('새 1'),
      suggestion('새 2'),
      suggestion('새 3'),
    ]);
    expect(outcome.kind).toBe('save');
    if (outcome.kind !== 'save') return;
    expect(outcome.items).toHaveLength(MAX_KEYWORDS);
    expect(outcome.items.slice(-2).map((item) => item.text)).toEqual(['새 1', '새 2']);
  });

  it('겹친 후보는 자리를 차지하지 않음 — 뒤의 새 후보가 들어감', () => {
    const current = Array.from({ length: MAX_KEYWORDS - 1 }, (_, index) =>
      row(index + 1, `있던 줄 ${index + 1}`, 'AUTO'),
    );
    const outcome = withSuggestions(current, [suggestion('있던 줄 1'), suggestion('새 1')]);
    expect(outcome.kind).toBe('save');
    if (outcome.kind !== 'save') return;
    expect(outcome.items.at(-1)?.text).toBe('새 1');
  });

  it('엔진이 후보를 하나도 안 주면(빈 글만 줘도) empty — 저장하지 않음', () => {
    const current = [row(1, '예전 추천', 'AUTO')];
    expect(withSuggestions(current, [])).toEqual({ kind: 'empty' });
    expect(withSuggestions(current, [suggestion('   ')])).toEqual({ kind: 'empty' });
  });

  it('후보가 다 이미 있는 글이면 nothingNew — 저장하지 않음', () => {
    const current = [row(1, '직접 쓴 글', 'USER'), row(2, '예전 추천', 'AUTO')];
    expect(withSuggestions(current, [suggestion('직접 쓴 글'), suggestion('예전 추천')])).toEqual({
      kind: 'nothingNew',
    });
  });

  it('목록이 다 찼으면 새 후보가 와도 nothingNew', () => {
    const current = Array.from({ length: MAX_KEYWORDS }, (_, index) =>
      row(index + 1, `있던 줄 ${index + 1}`, 'AUTO'),
    );
    expect(withSuggestions(current, [suggestion('새 1')])).toEqual({ kind: 'nothingNew' });
  });

  it('글·근거는 서버 최대 글자 수로 자름', () => {
    const outcome = withSuggestions(
      [],
      [suggestion('가'.repeat(MAX_KEYWORD_LENGTH + 5), '나'.repeat(MAX_WHY_LENGTH + 5))],
    );
    expect(outcome.kind).toBe('save');
    if (outcome.kind !== 'save') return;
    expect(outcome.items[0].text).toHaveLength(MAX_KEYWORD_LENGTH);
    expect(outcome.items[0].why).toHaveLength(MAX_WHY_LENGTH);
  });
});

describe('hasNoRoomForSuggestions', () => {
  it('직접 추가·추천 줄을 합쳐 다 찼으면 추천 자리가 없음', () => {
    const full = Array.from({ length: MAX_KEYWORDS }, (_, index) =>
      row(index + 1, `줄 ${index + 1}`, index % 2 === 0 ? 'USER' : 'AUTO'),
    );
    expect(hasNoRoomForSuggestions(full)).toBe(true);
    expect(hasNoRoomForSuggestions(full.slice(1))).toBe(false);
  });
});

describe('toKeywordList', () => {
  const saved = [row(1, '직접 쓴 글', 'USER')];

  it('받는 중이면 loading, 못 받았으면 failed, 받았으면 ready', () => {
    expect(toKeywordList({ status: 'pending', data: undefined })).toEqual({ state: 'loading' });
    expect(toKeywordList({ status: 'error', data: undefined })).toEqual({ state: 'failed' });
    expect(toKeywordList({ status: 'success', data: saved })).toEqual({
      state: 'ready',
      items: saved,
    });
  });

  it('다시 받기가 실패하면 예전 data가 남아 있어도 failed', () => {
    expect(toKeywordList({ status: 'error', data: saved })).toEqual({ state: 'failed' });
  });
});

describe('nextKeywordSave', () => {
  it('목록을 못 받았으면(GET 실패) 추가·지우기·추천 모두 저장할 목록을 만들지 않음 — PUT 안 함', () => {
    for (const list of [{ state: 'failed' as const }, { state: 'loading' as const }]) {
      const build = vi.fn((current: KeyMessage[]) => withAdded(current, '새 글'));
      expect(nextKeywordSave(list, build)).toBeNull();
      expect(nextKeywordSave(list, (current) => withRemoved(current, 1))).toBeNull();
      expect(
        nextKeywordSave(list, (current) => withSuggestions(current, [suggestion('새 추천')])),
      ).toBeNull();
      expect(build).not.toHaveBeenCalled();
    }
  });

  it('목록을 받았으면 서버에 있던 줄을 그대로 두고 새 목록을 만듦', () => {
    const list = toKeywordList({ status: 'success', data: [row(1, '직접 쓴 글', 'USER')] });
    expect(nextKeywordSave(list, (current) => withAdded(current, '새 글'))).toEqual([
      { text: '새 글', source: 'USER', why: null, slide: null },
      { text: '직접 쓴 글', source: 'USER', why: null, slide: null },
    ]);
  });
});
