// 발표 리포트 규칙: 다음 연습 배너에서 장을 부르는 말
import { describe, expect, it } from 'vitest';
import type { ReportSlideSpan } from '@/types/api';
import { focusName, groupFocusSlides } from './reportRules';

function span(order: number, page: number | null, startSec: number | null, improveCount = 1) {
  return {
    order,
    page,
    title: null,
    startSec,
    endSec: startSec === null ? null : startSec + 30,
    durationSec: 30,
    improveCount,
    spm: null,
    skipped: false,
    speedBars: [],
  } satisfies ReportSlideSpan;
}

describe('focusName', () => {
  it('쪽을 알면 "n장", 모르면 시작 시각으로 — "?장"으로 보이지 않게', () => {
    expect(focusName({ page: 7, startSec: 200, order: 1 })).toBe('7장');
    expect(focusName({ page: null, startSec: 200.6, order: 2 })).toBe('03:20 구간');
    // 시각도 모르면 장 순서로 — 둘 이상이어도 이름이 겹치지 않게
    expect(focusName({ page: null, startSec: null, order: 3 })).toBe('3번째 장');
    expect(focusName({ page: null, startSec: null, order: 5 })).toBe('5번째 장');
  });
});

describe('groupFocusSlides', () => {
  it('같은 쪽은 합치고, 쪽을 모르는 구간은 시작 시각을 들고 따로 남음', () => {
    const grouped = groupFocusSlides([
      span(1, 3, 10),
      span(2, null, 95),
      span(3, 3, 140, 2),
      span(4, null, 200, 0), // 고칠 점 없는 구간은 빠짐
    ]);
    expect(grouped).toEqual([
      { page: 3, startSec: 10, order: 1, improveCount: 3 },
      { page: null, startSec: 95, order: 2, improveCount: 1 },
    ]);
  });
});
