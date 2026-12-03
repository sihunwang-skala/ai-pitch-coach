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
  pickedCount,
  afterAdd,
  findPracticeItem,
  isSamePractice,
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

  // 답하지 못한 질문 둘 (하나는 서버가 스스로 다시 내기로 한 질문) + 대화에만 있는 질문
  const picking: QaReport = {
    ...report,
    comingBack,
    unanswered: [
      { question: '장애가 나면 몇 분 안에 복구하나요?', kind: 'question', reason: '답 못함' },
      { question: '교육은 몇 번 하나요?', kind: 'followup', reason: '답변이 길어 끊김' },
    ],
  };

  it('처음에는 모든 질문이 + (안 고름) — 답하지 못한 질문도, 서버가 스스로 다시 내기로 한 질문도 (12/3 피드백)', () => {
    expect(pickState(picking, NO_PICKS, '교육은 몇 번 하나요?')).toBe('none');
    expect(pickState(picking, NO_PICKS, '장애가 나면 몇 분 안에 복구하나요?')).toBe('none');
    expect(pickState(picking, NO_PICKS, '보안 인증은요?')).toBe('none');
    expect(questionsToAdd(nextRows(picking, NO_PICKS))).toEqual([]);
  });

  it('+를 누르면 고르기만 바뀌고, 다시 누르면 풀린다 (띄어쓰기가 달라도 같은 질문)', () => {
    const picked = togglePick(picking, NO_PICKS, '보안 인증은요?');
    expect(pickState(picking, picked, '보안  인증은요?')).toBe('picked');
    expect(
      pickState(picking, togglePick(picking, picked, '보안  인증은요?'), '보안 인증은요?'),
    ).toBe('none');
  });

  it('답하지 못한 질문도 체크할 수 있다 — 서버가 다시 내기로 한 질문이어도 (예전에는 잠겨서 체크가 안 됨)', () => {
    const on = togglePick(picking, NO_PICKS, '장애가 나면 몇 분 안에 복구하나요?');
    expect(pickState(picking, on, '장애가 나면 몇 분 안에 복구하나요?')).toBe('picked');
    const off = togglePick(picking, on, '장애가 나면 몇 분 안에 복구하나요?');
    expect(pickState(picking, off, '장애가 나면 몇 분 안에 복구하나요?')).toBe('none');
  });

  it("내가 넣은 질문(서버 이유 '내가 추가한 질문' 또는 이 화면에서 넣음)은 눌러도 그대로", () => {
    const mine: QaReport = {
      ...picking,
      comingBack: {
        ...comingBack,
        next: [{ ...comingBack.next[0], reason: '내가 추가한 질문' }],
      },
    };
    const question = '장애가 나면 몇 분 안에 복구하나요?';
    expect(pickState(mine, NO_PICKS, question)).toBe('added');
    expect(togglePick(mine, NO_PICKS, question)).toBe(NO_PICKS);
    const addedHere = afterAdd(NO_PICKS, ['보안 인증은요?']);
    expect(pickState(picking, addedHere, '보안 인증은요?')).toBe('added');
  });

  it('칸의 줄: 답하지 못한 질문(체크 안 됨) 뒤에 +로 고른 질문, 보낼 것은 골라 둔 것만', () => {
    const picks = togglePick(picking, NO_PICKS, '보안 인증은요?');
    const rows = nextRows(picking, picks);
    expect(rows.map((row) => [row.question, row.state, row.sub])).toEqual([
      ['장애가 나면 몇 분 안에 복구하나요?', 'none', '질문'],
      ['교육은 몇 번 하나요?', 'none', '꼬리질문'],
      ['보안 인증은요?', 'picked', '고른 질문'],
    ]);
    expect(questionsToAdd(rows)).toEqual(['보안 인증은요?']);
    const more = togglePick(picking, picks, '교육은 몇 번 하나요?');
    expect(questionsToAdd(nextRows(picking, more))).toEqual([
      '교육은 몇 번 하나요?',
      '보안 인증은요?',
    ]);
  });

  it('넣고 나면 +로 고른 줄도 답하지 못한 질문도 그 자리에 넣었다고 표시', () => {
    let picks = togglePick(picking, NO_PICKS, '보안 인증은요?');
    picks = togglePick(picking, picks, '교육은 몇 번 하나요?');
    const after = afterAdd(picks, ['보안 인증은요?', '교육은 몇 번 하나요?']);
    expect(after.picked).toEqual([]);
    expect(nextRows(picking, after).map((row) => [row.question, row.state, row.sub])).toEqual([
      ['장애가 나면 몇 분 안에 복구하나요?', 'none', '질문'],
      ['교육은 몇 번 하나요?', 'added', '꼬리질문 · 다음 회차에 넣었어요'],
      ['보안 인증은요?', 'added', '고른 질문 · 다음 회차에 넣었어요'],
    ]);
    expect(pickState(picking, after, '보안 인증은요?')).toBe('added');
  });

  it('답하지 못한 질문이 없어도 +로 고른 질문을 넣은 뒤 그 줄이 남는다 (칸이 사라져 바뀐 것처럼 보였음)', () => {
    const noMissed: QaReport = { ...picking, unanswered: [] };
    const picks = togglePick(noMissed, NO_PICKS, '보안 인증은요?');
    const after = afterAdd(picks, ['보안 인증은요?']);
    const rows = nextRows(noMissed, after);
    expect(rows.map((row) => [row.question, row.state, row.sub])).toEqual([
      ['보안 인증은요?', 'added', '고른 질문 · 다음 회차에 넣었어요'],
    ]);
    expect(questionsToAdd(rows)).toEqual([]);
    expect(pickedCount(rows)).toBe(1);
  });

  it("리포트를 닫았다 열어도(고르기 초기화) 서버에 '내가 추가한 질문'으로 남은 고른 질문 줄은 넣은 상태로 보인다", () => {
    const reopened: QaReport = {
      ...picking,
      comingBack: {
        ...comingBack,
        next: [
          ...comingBack.next, // 서버가 스스로 다시 내는 질문 — 줄로 늘리지 않음
          { ...comingBack.next[0], question: '보안  인증은요?', reason: '내가 추가한 질문' },
          { ...comingBack.next[0], question: '교육은 몇 번 하나요?', reason: '내가 추가한 질문' },
        ],
      },
    };
    const rows = nextRows(reopened, NO_PICKS);
    expect(rows.map((row) => [row.question, row.state, row.sub])).toEqual([
      ['장애가 나면 몇 분 안에 복구하나요?', 'none', '질문'],
      ['교육은 몇 번 하나요?', 'added', '꼬리질문 · 다음 회차에 넣었어요'],
      ['보안  인증은요?', 'added', '고른 질문 · 다음 회차에 넣었어요'],
    ]);
    expect(questionsToAdd(rows)).toEqual([]);
    expect(pickedCount(rows)).toBe(2);
    // 이 화면에서 방금 넣은 것과 서버 목록이 겹쳐도(띄어쓰기 차이 포함) 한 줄만
    const after = afterAdd(NO_PICKS, ['보안 인증은요?']);
    expect(nextRows(reopened, after).filter((row) => row.sub.startsWith('고른 질문'))).toHaveLength(
      1,
    );
  });

  it("칸 제목의 수는 +로 고르거나 넣은 질문만 셈 — 처음엔 0 ('다음 회차에서 다시 질문할 질문 n개')", () => {
    expect(pickedCount(nextRows(picking, NO_PICKS))).toBe(0);
    let picks = togglePick(picking, NO_PICKS, '보안 인증은요?');
    picks = togglePick(picking, picks, '교육은 몇 번 하나요?');
    expect(pickedCount(nextRows(picking, picks))).toBe(2);
    const after = afterAdd(picks, ['교육은 몇 번 하나요?']);
    expect(pickedCount(nextRows(picking, after))).toBe(1); // 넣은 줄도 셈 (afterAdd가 넣지 않은 고르기는 비움)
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

describe('연습 고르기', () => {
  const history = [
    { reportId: 12, practice: 1, practicedAt: '2026-12-03T17:24:00', talkId: 't2', round: 3 },
    { reportId: 11, practice: 2, practicedAt: '2026-12-02T16:21:03', talkId: 't1', round: 2 },
  ];

  it("한 줄은 발표 리포트처럼 '몇 회차 · 날짜 시각'만 ('마지막 연습'·'연습' 없음, 12/3 피드백)", () => {
    expect(practiceOptionText(history[0], 1)).toBe('3회차 · 12.03 17:24');
    // 예전 서버라 회차가 없으면 목록 순서로 셈
    expect(practiceOptionText({ ...history[1], round: undefined }, 1)).toBe('1회차 · 12.02 16:21');
  });

  it('종료 직후 연 리포트는 발표 번호·연습 번호가 같은 줄', () => {
    expect(findPracticeItem(history, 't1', 2)?.reportId).toBe(11);
    expect(findPracticeItem(history, 't1', 1)).toBeNull(); // 연습 번호는 발표마다 1부터라 발표 번호까지 봄
  });

  it('종료 직후 연 리포트가 마지막 연습이면 고를 수 있음 (끝난 시각까지 같아야)', () => {
    const at = { ...report, practicedAt: '2026-12-03T08:24:00+00:00' };
    expect(isSamePractice(at, at)).toBe(true);
    expect(isSamePractice(at, { ...at, practicedAt: '2026-12-02T08:24:00+00:00' })).toBe(false);
    expect(isSamePractice(at, { ...at, practice: 3 })).toBe(false);
    expect(isSamePractice(at, null)).toBe(false);
  });
});
