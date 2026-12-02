import { describe, expect, it } from 'vitest';
import { withComingBack } from '@/queries/qaReport';
import type { QaAnswerItem, QaComingBack, QaQuestionSet, QaReport } from '@/types/api';
import {
  evaluatorBadge,
  evaluatorCountsText,
  evaluatorName,
  evaluatorTone,
  followupSummary,
  formatAnswerTime,
  hasFeedback,
  isComingNext,
  itemHeading,
  nextRows,
  NO_PICKS,
  pickState,
  practiceOptionText,
  questionsToAdd,
  setDuration,
  setStatusTone,
  showsComingBack,
  togglePick,
  totalQuestions,
  verdictCountTone,
  verdictCounts,
  verdictTone,
} from './qaReportRules';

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

  // 답하지 못한 질문 둘 (하나는 서버가 이미 다시 내기로 함) + 대화에만 있는 질문
  const picking: QaReport = {
    ...report,
    comingBack,
    unanswered: [
      { question: '장애가 나면 몇 분 안에 복구하나요?', kind: 'question', reason: '답 못함' },
      { question: '교육은 몇 번 하나요?', kind: 'followup', reason: '시간이 없어 묻지 못함' },
    ],
  };

  it('+를 누르면 고르기만 바뀌고, 다시 누르면 풀린다 (띄어쓰기가 달라도 같은 질문)', () => {
    const picked = togglePick(picking, NO_PICKS, '보안 인증은요?');
    expect(pickState(picking, picked, '보안  인증은요?')).toBe('picked');
    expect(
      pickState(picking, togglePick(picking, picked, '보안  인증은요?'), '보안 인증은요?'),
    ).toBe('none');
  });

  it('답하지 못한 질문은 처음부터 골라져 있고, 누르면 풀린다', () => {
    expect(pickState(picking, NO_PICKS, '교육은 몇 번 하나요?')).toBe('picked');
    const off = togglePick(picking, NO_PICKS, '교육은 몇 번 하나요?');
    expect(pickState(picking, off, '교육은 몇 번 하나요?')).toBe('none');
    expect(off.picked).toEqual([]);
  });

  it('이미 넣은 질문은 눌러도 그대로 (풀리지 않음)', () => {
    const question = '장애가 나면 몇 분 안에 복구하나요?';
    expect(pickState(picking, NO_PICKS, question)).toBe('added');
    expect(togglePick(picking, NO_PICKS, question)).toBe(NO_PICKS);
  });

  it('칸의 줄: 답하지 못한 질문 뒤에 +로 고른 질문, 보낼 것은 골라 둔 것만', () => {
    const picks = togglePick(picking, NO_PICKS, '보안 인증은요?');
    const rows = nextRows(picking, picks);
    expect(rows.map((row) => [row.question, row.state, row.sub])).toEqual([
      ['장애가 나면 몇 분 안에 복구하나요?', 'added', '질문 · 다음 회차에 넣었어요'],
      ['교육은 몇 번 하나요?', 'picked', '꼬리질문'],
      ['보안 인증은요?', 'picked', '고른 질문'],
    ]);
    expect(questionsToAdd(rows)).toEqual(['교육은 몇 번 하나요?', '보안 인증은요?']);
    const off = togglePick(picking, picks, '교육은 몇 번 하나요?');
    expect(questionsToAdd(nextRows(picking, off))).toEqual(['보안 인증은요?']);
  });

  it('넣고 나면 +로 고른 줄은 칸에서 빠진다 (다시 나오는 질문으로 감)', () => {
    const picks = togglePick(picking, NO_PICKS, '보안 인증은요?');
    const added: QaReport = {
      ...picking,
      comingBack: {
        ...comingBack,
        next: [
          ...comingBack.next,
          {
            question: '보안 인증은요?',
            reason: '내가 추가한 질문',
            fromPractice: 3,
            correct: 0,
            need: 2,
          },
        ],
      },
    };
    expect(nextRows(added, picks).map((row) => row.question)).toEqual([
      '장애가 나면 몇 분 안에 복구하나요?',
      '교육은 몇 번 하나요?',
    ]);
    expect(pickState(added, picks, '보안 인증은요?')).toBe('added');
  });

  it("'다시 나오는 질문' 칸은 내가 넣은 질문이 있을 때만 보인다", () => {
    expect(showsComingBack(comingBack, false)).toBe(false); // 서버가 고른 질문뿐
    expect(showsComingBack(comingBack, true)).toBe(true); // 방금 넣음
    const mine: QaComingBack = {
      ...comingBack,
      next: [{ ...comingBack.next[0], reason: '내가 추가한 질문' }],
    };
    expect(showsComingBack(mine, false)).toBe(true); // 전에 넣어 둠 (새로 고친 뒤)
    expect(showsComingBack({ next: [], later: [], done: [] }, true)).toBe(false);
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

describe('화면 표시', () => {
  const item = (
    n: number,
    kind: QaAnswerItem['kind'],
    verdict: QaAnswerItem['verdict'],
    seconds: number | null,
    extra: Partial<QaAnswerItem> = {},
  ): QaAnswerItem => ({
    n,
    kind,
    label: null,
    question: `질문 ${n}`,
    answer: '답',
    verdict,
    tags: [],
    seconds,
    good: '',
    improve: '',
    betterAnswer: '',
    needsCheck: false,
    evidence: [],
    lens: null,
    mine: false,
    review: false,
    interruptKind: null,
    ...extra,
  });
  const set: QaQuestionSet = {
    n: 3,
    evaluator: 'security',
    status: '약함',
    followups: 2,
    interjections: 1,
    items: [
      item(1, 'question', '맞음', 38, { review: true }),
      item(2, 'followup', '부분 맞음', 52, { improve: '근거를 들어 보세요' }),
      item(3, 'interjection', '틀림', 21),
      item(4, 'followup', '모름', 78),
    ],
  };

  it('답한 시간은 분:초, 묶음의 대화 시간은 Q&A가 잰 시간 (없으면 답한 시간의 합)', () => {
    expect(formatAnswerTime(38)).toBe('0:38');
    expect(formatAnswerTime(null)).toBeNull();
    expect(setDuration(set)).toBe(189);
    expect(formatAnswerTime(setDuration(set))).toBe('3:09');
    expect(setDuration({ ...set, talkSeconds: 245.4 })).toBe(245.4);
    expect(setDuration({ ...set, talkSeconds: null })).toBe(189);
  });

  it('목록 줄 아래에는 첫 질문을 뺀 꼬리질문·끼어들기 수와 판정 점', () => {
    expect(followupSummary(set)?.text).toBe('꼬리질문 2건 · 끼어들기 1건');
    expect(followupSummary(set)?.items.map((x) => x.verdict)).toEqual([
      '부분 맞음',
      '틀림',
      '모름',
    ]);
    expect(followupSummary({ ...set, items: [set.items[0]] })).toBeNull();
  });

  it('대화 머리글: 첫 질문은 위원 · 질문, 꼬리질문은 깊이별 색, 끼어들기는 빨강', () => {
    expect(itemHeading(set, set.items[0], '보안·법규 평가위원')).toEqual({
      text: '보안·법규 평가위원 · 질문 · 다시 나온 질문',
      tone: 'neutral',
    });
    expect(itemHeading(set, set.items[1], '보안·법규 평가위원')).toEqual({
      text: '꼬리질문 1',
      tone: 'warn',
    });
    expect(itemHeading(set, set.items[3], '보안·법규 평가위원')).toEqual({
      text: '꼬리질문 2',
      tone: 'bad',
    });
    expect(itemHeading(set, set.items[2], '기술 평가위원').tone).toBe('bad');
  });

  it('색: 판정 · 위원 판정 · 묶음 상태', () => {
    expect([
      verdictTone('맞음'),
      verdictTone('부분 맞음'),
      verdictTone('틀림'),
      verdictTone('모름'),
      verdictTone(null),
    ]).toEqual(['good', 'warn', 'bad', 'neutral', 'neutral']);
    expect(verdictCountTone('모름')).toBe('warn');
    expect([
      evaluatorTone('잘 받아냄'),
      evaluatorTone('흔들림'),
      evaluatorTone('막힘'),
      evaluatorTone('평가하지 못함'),
    ]).toEqual(['good', 'warn', 'bad', 'neutral']);
    expect([
      setStatusTone('충분'),
      setStatusTone('보통'),
      setStatusTone('약함'),
      setStatusTone('답변 없음'),
    ]).toEqual(['good', 'neutral', 'warn', 'bad']);
  });

  it('위원 두 글자 · 질문 수 글 · 전체 글', () => {
    expect(evaluatorBadge('security', '보안·법규 평가위원')).toBe('보안');
    expect(evaluatorBadge('legal', '법무 평가위원')).toBe('법무');
    expect(evaluatorCountsText(report.evaluators[0])).toBe('질문 2개 · 꼬리질문 1건');
    expect(totalQuestions(report.summary)).toBe(3);
    expect(totalQuestions({ ...report.summary, answers: null })).toBe(
      verdictCounts(report.summary).reduce((sum, { count }) => sum + count, 0),
    );
  });

  it('피드백은 잘한 점·아쉬운 점·예시 답 중 하나라도 있으면 펼칠 수 있음', () => {
    expect(hasFeedback(set.items[1])).toBe(true);
    expect(hasFeedback(set.items[0])).toBe(false);
  });
});

describe('practiceOptionText', () => {
  it('연습 고르기 한 줄: 끝난 날짜·시각, 가장 최근 것에는 마지막 (N번째 연습 대신, #10)', () => {
    const item = { reportId: 12, practice: 2, practicedAt: '2026-12-02T16:21:03' };
    expect(practiceOptionText(item, true)).toBe('12.02 16:21 연습 · 마지막');
    expect(practiceOptionText(item, false)).toBe('12.02 16:21 연습');
  });
});
