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

function view(slides: ScriptSlide[], slidesKey: string | null = '11-v1'): ScriptView {
  return {
    slides,
    slidesKey,
    keywords: [],
    estimatedTotalSec: 0,
    limitSec: null,
    importedFile: null,
  };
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
  const waiting = view([slide(1, null)], '11-v1');
  const ready = view([slide(1, '/img/1.jpg')], '11-v1');
  const waitingNew = view([slide(1, null)], '11-v2'); // 자료를 다시 올림

  it('그림이 없는 것을 처음 보면 그때부터 5초마다 다시 받는다', () => {
    expect(nextImagePoll(waiting, null, 1000)).toEqual({
      interval: 5000,
      wait: { slidesKey: '11-v1', since: 1000 },
    });
  });

  it('처음 본 때부터 1분이 지나면 그만 받는다 (기다림은 그대로 기억)', () => {
    const wait = { slidesKey: '11-v1', since: 1000 };
    expect(nextImagePoll(waiting, wait, 60999)).toEqual({ interval: 5000, wait });
    expect(nextImagePoll(waiting, wait, 61000)).toEqual({ interval: false, wait });
  });

  it('옛 자료에서 1분을 다 쓴 뒤 새 자료를 올리면 다시 기다린다', () => {
    const used = nextImagePoll(waiting, { slidesKey: '11-v1', since: 1000 }, 500000);
    expect(used.interval).toBe(false); // 옛 자료는 더 기다리지 않음

    // 화면을 그대로 둔 채 자료가 바뀜 (그림이 생긴 적 없이 바로 새 자료)
    expect(nextImagePoll(waitingNew, used.wait, 500000)).toEqual({
      interval: 5000,
      wait: { slidesKey: '11-v2', since: 500000 },
    });
  });

  it('그림이 생기면 기다림을 지워서, 같은 자료의 그림이 다시 없어져도 새로 1분을 센다', () => {
    const afterReady = nextImagePoll(ready, { slidesKey: '11-v1', since: 1000 }, 500000);
    expect(afterReady).toEqual({ interval: false, wait: null });
    expect(nextImagePoll(waiting, afterReady.wait, 900000)).toEqual({
      interval: 5000,
      wait: { slidesKey: '11-v1', since: 900000 },
    });
  });

  it('장이 없거나 아직 못 받았으면 받지 않는다', () => {
    expect(nextImagePoll(view([]), null, 1000)).toEqual({ interval: false, wait: null });
    expect(nextImagePoll(undefined, null, 1000)).toEqual({ interval: false, wait: null });
  });
});
