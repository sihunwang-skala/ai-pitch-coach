// src/queries/script.test.ts — 장표 그림을 기다리며 스크립트를 다시 받을지 (#171 승민 님)
import { describe, expect, it } from 'vitest';
import type { ScriptSlide, ScriptView } from '@/types/api';
import { isWaitingForImages } from './script';

function slide(slideNo: number, imageUrl: string | null): ScriptSlide {
  return {
    slideNo,
    title: null,
    sourceText: null,
    imageUrl,
    text: '',
    aiDraft: false,
    estimatedSec: 0,
    recommendedSec: null,
    keywordCount: 0,
  };
}

function view(slides: ScriptSlide[]): ScriptView {
  return { slides, keywords: [], estimatedTotalSec: 0, limitSec: null };
}

describe('isWaitingForImages', () => {
  it('장은 있는데 그림이 하나도 없으면 기다린다', () => {
    expect(isWaitingForImages(view([slide(1, null), slide(2, null)]))).toBe(true);
  });

  it('그림이 일부라도 있으면 기다리지 않는다 (다시 받으면 보이던 그림도 다시 내려받음)', () => {
    expect(isWaitingForImages(view([slide(1, '/img/1.jpg'), slide(2, null)]))).toBe(false);
    expect(isWaitingForImages(view([slide(1, '/img/1.jpg'), slide(2, '/img/2.jpg')]))).toBe(false);
  });

  it('장이 없거나 아직 못 받았으면 기다리지 않는다', () => {
    expect(isWaitingForImages(view([]))).toBe(false);
    expect(isWaitingForImages(undefined)).toBe(false);
  });
});
