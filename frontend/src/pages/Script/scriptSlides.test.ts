import { describe, expect, it } from 'vitest';
import type { ScriptSlide } from '@/types/api';
import { getRewriteNotice, isAllBlank } from './scriptSlides';

// 글만 다른 장 하나
function slide(slideNo: number, text: string): ScriptSlide {
  return {
    slideNo,
    title: null,
    sourceText: null,
    imageUrl: null,
    text,
    aiDraft: false,
    estimatedSec: 0,
    recommendedSec: null,
    keywordCount: 0,
  };
}

describe('isAllBlank', () => {
  it('장이 없으면 false (발표 자료를 아직 안 올림 — 다른 안내가 보임)', () => {
    expect(isAllBlank([])).toBe(false);
  });

  it('모든 장이 빈 글이거나 공백뿐이면 true (노트 없는 자료)', () => {
    expect(isAllBlank([slide(1, ''), slide(2, '  \n ')])).toBe(true);
  });

  it('한 장이라도 글이 있으면 false', () => {
    expect(isAllBlank([slide(1, ''), slide(2, '안녕하십니까')])).toBe(false);
  });
});

describe('getRewriteNotice — AI로 고친 글에 붙는 안내', () => {
  it('문제가 없으면 null', () => {
    expect(getRewriteNotice({ truncated: false, barelyShortened: false })).toBeNull();
  });

  it('잘렸으면 잘렸다고 (거의 안 줄었어도 잘림을 먼저)', () => {
    expect(getRewriteNotice({ truncated: true, barelyShortened: true })).toBe(
      '고친 글이 길어서 뒷부분이 잘렸어요. 끝부분을 확인해 주세요.',
    );
  });

  it('더 짧게가 거의 안 줄었으면 알려 줌', () => {
    expect(getRewriteNotice({ truncated: false, barelyShortened: true })).toBe(
      '거의 줄지 않았어요. 한 번 더 눌러 보거나 직접 줄여 주세요.',
    );
  });
});
