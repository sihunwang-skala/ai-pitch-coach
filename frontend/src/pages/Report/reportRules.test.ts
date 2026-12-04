// 발표 리포트 규칙: 다음 연습 배너에서 장을 부르는 말 · 장 막대로 고른 장의 문제 구간
import { describe, expect, it } from 'vitest';
import type { ReportAlert, ReportSlideSpan } from '@/types/api';
import { fiveItemBasisText, focusName, groupFocusSlides, problemsInSlide } from './reportRules';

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

function alertAt(startSec: number, slide: number | null = null): ReportAlert {
  return {
    code: null,
    type: 'improve',
    item: null,
    slide,
    startSec,
    endSec: startSec + 5,
    text: `${startSec}초`,
    tip: null,
  };
}

describe('problemsInSlide (12/4 인서 님 — 장 막대를 누르면 그 장 구간만)', () => {
  const problems = [alertAt(10), alertAt(29.9), alertAt(30), alertAt(65)];

  it('그 장의 시작~끝 안에서 시작한 구간만 — 끝 시각에 시작한 구간은 다음 장', () => {
    expect(problemsInSlide(problems, span(1, 1, 0)).map((p) => p.startSec)).toEqual([10, 29.9]);
    expect(problemsInSlide(problems, span(2, 2, 30)).map((p) => p.startSec)).toEqual([30]);
  });

  it('같은 장으로 돌아간 칸은 시각으로 따로 — 장 번호가 같아도 다른 칸 구간은 안 섞임', () => {
    const back = span(3, 1, 60);
    expect(problemsInSlide(problems, back).map((p) => p.startSec)).toEqual([65]);
  });

  it('구간에 붙은 장 번호가 다르면 시각이 맞아도 뺌 — 목록 제목과 고른 장이 같게', () => {
    const labeled = [alertAt(10, 1), alertAt(12, 2), alertAt(14, null)];
    expect(problemsInSlide(labeled, span(1, 1, 0)).map((p) => p.startSec)).toEqual([10, 14]);
  });

  it('말하지 않고 넘긴 장(시각 없음)이나 구간이 없는 장은 빈 목록', () => {
    expect(problemsInSlide(problems, span(4, 5, null))).toEqual([]);
    expect(problemsInSlide(problems, span(5, 6, 200))).toEqual([]);
  });
});

// #427: 다섯 항목 중 측정한 항목끼리 같은 비중 평균 (3개 미만이면 보류)
describe('fiveItemBasisText', () => {
  const score = (basisUsed: number, total100: number | null) =>
    ({ total100, basisUsed, basisOf: 5, history: [] }) as unknown as Parameters<typeof fiveItemBasisText>[0];
  it('다섯 항목이면 각 20%', () => expect(fiveItemBasisText(score(5, 88))).toBe('5/5개 측정 · 각 항목 20%'));
  it('네 항목이면 각 25%', () => expect(fiveItemBasisText(score(4, 80))).toBe('4/5개 측정 · 측정한 4개 항목 각 25%'));
  it('세 항목이면 같은 비중', () => expect(fiveItemBasisText(score(3, 80))).toBe('3/5개 측정 · 측정한 3개 항목 같은 비중'));
  it('보류면 보류', () => expect(fiveItemBasisText(score(2, null))).toBe('2/5개 측정 · 종합점수 보류'));
});
