import { describe, expect, it } from 'vitest';
import type { ScriptKeyword, ScriptSlide } from '@/types/api';
import { findPlaceSlideNo } from './keywordCheck';

// 장표 글·제목만 다른 장 하나
function slide(slideNo: number, title: string | null, sourceText: string | null): ScriptSlide {
  return {
    slideNo,
    title,
    sourceText,
    imageUrl: null,
    text: '',
    aiDraft: false,
    estimatedSec: 0,
    recommendedSec: null,
    keywordCount: 0,
  };
}

function keyword(text: string): ScriptKeyword {
  return { id: 1, text, slideNos: [] };
}

describe('findPlaceSlideNo', () => {
  const slides = [
    slide(1, '표지', null),
    slide(2, '구축 방식', '3단계 구축\n무중단전환 절차'),
    slide(3, '무중단 전환', null),
  ];

  it('장표 글에 키워드가 있으면 그 장 — 공백은 빼고 비교', () => {
    expect(findPlaceSlideNo(keyword('무중단 전환'), slides, 1)).toBe(2);
  });

  it('장표 글에 없고 제목에 있으면 그 장', () => {
    expect(findPlaceSlideNo(keyword('표지'), slides, 3)).toBe(1);
  });

  it('어느 장에도 없으면 지금 쓰는 장', () => {
    expect(findPlaceSlideNo(keyword('24시간 관제'), slides, 3)).toBe(3);
  });

  it('빈 키워드는 아무 장에도 없는 것으로 봄', () => {
    expect(findPlaceSlideNo(keyword('  '), slides, 2)).toBe(2);
  });
});
