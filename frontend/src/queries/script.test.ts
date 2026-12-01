// src/queries/script.test.ts — 장표 그림을 기다리며 스크립트를 다시 받을지, 얼마 동안 받을지 (#171 승민 님)
import { describe, expect, it } from 'vitest';
import type { ScriptSlide, ScriptView } from '@/types/api';
import { isWaitingForImages, nextImagePoll } from './script';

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

describe('nextImagePoll', () => {
  const waiting = view([slide(1, null)]);
  const ready = view([slide(1, '/img/1.jpg')]);

  it('그림이 없는 것을 처음 보면 그때부터 5초마다 다시 받는다', () => {
    expect(nextImagePoll(waiting, null, 1000)).toEqual({ interval: 5000, waitingSince: 1000 });
  });

  it('처음 본 때부터 1분이 지나면 그만 받는다 (시작 때는 그대로 기억)', () => {
    expect(nextImagePoll(waiting, 1000, 60999)).toEqual({ interval: 5000, waitingSince: 1000 });
    expect(nextImagePoll(waiting, 1000, 61000)).toEqual({ interval: false, waitingSince: 1000 });
  });

  it('그림이 생기면 시작 때를 지워서, 자료를 다시 올려 그림이 없어지면 새로 1분을 센다', () => {
    const afterReady = nextImagePoll(ready, 1000, 500000);
    expect(afterReady).toEqual({ interval: false, waitingSince: null });
    // 한참 뒤(이미 1분을 훌쩍 넘김) 자료를 다시 올려 그림이 다시 없어짐
    expect(nextImagePoll(waiting, afterReady.waitingSince, 900000)).toEqual({
      interval: 5000,
      waitingSince: 900000,
    });
  });

  it('장이 없거나 아직 못 받았으면 받지 않는다', () => {
    expect(nextImagePoll(view([]), null, 1000)).toEqual({ interval: false, waitingSince: null });
    expect(nextImagePoll(undefined, null, 1000)).toEqual({ interval: false, waitingSince: null });
  });
});
