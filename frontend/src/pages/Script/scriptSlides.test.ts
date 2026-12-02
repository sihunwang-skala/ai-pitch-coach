import { describe, expect, it } from 'vitest';
import type { ScriptSlide } from '@/types/api';
import { isAllBlank } from './scriptSlides';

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
