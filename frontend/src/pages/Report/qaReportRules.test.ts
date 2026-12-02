import { describe, expect, it } from 'vitest';
import { withComingBack } from '@/queries/qaReport';
import type { QaComingBack, QaReport } from '@/types/api';
import { evaluatorName, isComingNext, toggleNextRound, verdictCounts } from './qaReportRules';

const comingBack: QaComingBack = {
  next: [
    {
      question: '장애가 나면  몇 분 안에 복구하나요?',
      reason: null,
      fromPractice: 3,
      correct: 0,
      need: 2,
    },
  ],
  later: [],
  done: [],
};

const report: QaReport = {
  practice: 2,
  summary: {
    verdicts: { 맞음: 2, 틀림: 1 },
    avgSeconds: 21.4,
    answers: 3,
    first: 2,
    followups: 1,
    interjections: 0,
    graded: 3,
  },
  evaluators: [
    {
      key: 'tech',
      name: '기술 평가위원',
      verdict: '흔들림',
      questions: 2,
      followups: 1,
      interjections: 0,
      good: [],
      improve: [],
    },
  ],
  sets: [],
  unanswered: [],
  comingBack,
};

describe('verdictCounts', () => {
  it('맞음 · 부분 맞음 · 틀림 · 모름 순서로, 없는 판정은 0', () => {
    expect(verdictCounts(report.summary)).toEqual([
      { verdict: '맞음', count: 2 },
      { verdict: '부분 맞음', count: 0 },
      { verdict: '틀림', count: 1 },
      { verdict: '모름', count: 0 },
    ]);
  });
});

describe('evaluatorName', () => {
  it('위원 카드의 이름, 카드에 없는 위원은 AI 평가위원', () => {
    expect(evaluatorName(report, 'tech')).toBe('기술 평가위원');
    expect(evaluatorName(report, 'people')).toBe('AI 평가위원');
  });
});

describe('다음 연습 질문 (+ 버튼)', () => {
  it('띄어쓰기만 다르면 같은 질문으로 봄', () => {
    expect(isComingNext(comingBack, '장애가 나면 몇 분 안에 복구하나요?')).toBe(true);
    expect(isComingNext(comingBack, '보안 인증은요?')).toBe(false);
  });

  it('안 나오는 질문은 넣고, 이미 나오는 질문은 뺌', () => {
    expect(toggleNextRound(comingBack, '보안 인증은요?')).toEqual({
      add: ['보안 인증은요?'],
      remove: [],
    });
    expect(toggleNextRound(comingBack, '장애가 나면 몇 분 안에 복구하나요?')).toEqual({
      add: [],
      remove: ['장애가 나면 몇 분 안에 복구하나요?'],
    });
  });

  it('받은 다음 질문 목록을 캐시의 리포트에 넣고, 리포트가 없으면 그대로', () => {
    const changed: QaComingBack = { next: [], later: [], done: [] };
    expect(withComingBack({ status: 'READY', report }, changed)?.report?.comingBack).toBe(changed);
    expect(withComingBack({ status: 'GRADING', report: null }, changed)).toEqual({
      status: 'GRADING',
      report: null,
    });
    expect(withComingBack(undefined, changed)).toBeUndefined();
  });
});
