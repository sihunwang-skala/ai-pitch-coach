// 제안 홈 규칙: 연습 횟수 말, 달력(연습한 날·오늘·발표일), 연속 연습 날 수
import { describe, expect, it } from 'vitest';
import type { AttemptSummary, ProposalHomeView } from '@/types/api';
import {
  countWord,
  homeCalendar,
  homeSteps,
  homeSummary,
  homeTitle,
  homeTodoItems,
  needsQaSync,
  recentAttempts,
} from './homeRules';

function attempt(
  attemptNo: number,
  rehearsedAt: string,
  status: AttemptSummary['status'] = 'DONE',
) {
  return {
    attemptId: attemptNo,
    attemptNo,
    status,
    failReason: null,
    videoSource: 'RECORDING',
    rehearsedAt,
    durationSec: 600,
    totalScore: null,
    rubricVersion: null,
    totalItems: [],
  } satisfies AttemptSummary;
}

const TODAY = new Date(2026, 10, 16); // 2026-11-16 (월)

function cell(calendar: ReturnType<typeof homeCalendar>, day: number) {
  return calendar.weeks.flat().find((item) => item.day === day);
}

describe('countWord', () => {
  it('열 번까지는 우리말, 그 위는 숫자', () => {
    expect(countWord(1)).toBe('한 번');
    expect(countWord(2)).toBe('두 번');
    expect(countWord(10)).toBe('열 번');
    expect(countWord(11)).toBe('11번');
  });
});

describe('homeCalendar', () => {
  it('오늘이 있는 달을 일요일부터 7칸씩, 연습한 날·오늘·발표일을 표시', () => {
    const calendar = homeCalendar(
      '2026-11-28',
      12,
      [attempt(1, '2026-11-14T10:00:00'), attempt(2, '2026-11-15T21:00:00')],
      TODAY,
    );
    expect(calendar.title).toBe('발표까지 12일');
    expect(calendar.monthLabel).toBe('2026년 11월');
    expect(calendar.weeks[0][0].day).toBe(1); // 2026-11-01은 일요일
    expect(calendar.weeks.every((week) => week.length === 7)).toBe(true);
    expect(cell(calendar, 14)?.practiced).toBe(true);
    expect(cell(calendar, 16)?.today).toBe(true);
    expect(cell(calendar, 28)?.presentation).toBe(true);
  });

  it('오늘 아직 안 했으면 어제부터 이어서 센 날 수', () => {
    const calendar = homeCalendar(
      null,
      null,
      [attempt(1, '2026-11-14T10:00:00'), attempt(2, '2026-11-15T21:00:00')],
      TODAY,
    );
    expect(calendar.streak).toBe(2);
    expect(calendar.title).toBe('발표 달력');
  });

  it('하루라도 비면 거기서 끊기고, 분석이 안 끝난 회차는 연습한 날로 안 셈', () => {
    const calendar = homeCalendar(
      '2026-11-16',
      0,
      [
        attempt(1, '2026-11-13T10:00:00'),
        attempt(2, '2026-11-15T10:00:00'),
        attempt(3, '2026-11-16T09:00:00', 'ANALYZING'),
      ],
      TODAY,
    );
    expect(calendar.streak).toBe(1);
    expect(cell(calendar, 16)?.practiced).toBe(false);
    expect(calendar.title).toBe('오늘 발표해요');
  });
});

describe('지난 발표', () => {
  it('발표일이 지나면 달력은 발표한 달을 그림 (발표 당일까지는 오늘이 있는 달)', () => {
    const past = homeCalendar('2026-10-30', -17, [attempt(1, '2026-10-28T10:00:00')], TODAY);
    expect(past.title).toBe('발표가 끝났어요');
    expect(past.monthLabel).toBe('2026년 10월');
    expect(cell(past, 30)?.presentation).toBe(true);
    expect(cell(past, 28)?.practiced).toBe(true);
    expect(past.weeks.flat().some((item) => item.today)).toBe(false);

    const sameDay = homeCalendar('2026-11-16', 0, [], TODAY);
    expect(sameDay.monthLabel).toBe('2026년 11월');
  });

  it('히어로 제목: 지난 날을 세지 않고 발표가 끝났다고', () => {
    expect(homeTitle(null)).toBe('제안 발표 준비');
    expect(homeTitle(0)).toBe('제안 발표 D-day');
    expect(homeTitle(5)).toBe('제안 발표 D-5');
    expect(homeTitle(-6)).toBe('발표가 끝났어요');
  });
});

describe('recentAttempts', () => {
  it('끝난 회차 중 최근 3개를 회차 순으로', () => {
    const list = [4, 1, 3, 2, 5].map((no) => attempt(no, '2026-11-10T10:00:00'));
    list.push(attempt(6, '2026-11-11T10:00:00', 'FAILED'));
    expect(recentAttempts(list).map((item) => item.attemptNo)).toEqual([3, 4, 5]);
  });
});

describe('homeSteps', () => {
  const done = {
    attemptId: 1,
    attemptNo: 1,
    durationSec: 600,
    messagesDelivered: 3,
    messagesTotal: 4,
    fillerCount: 2,
    fillerInRange: true,
  };
  const home = (patch: Partial<ProposalHomeView>): ProposalHomeView => ({
    presentationMinutes: 15,
    slidePageCount: 6,
    slidesUploaded: true,
    scriptImported: false,
    analyzing: false,
    qaPracticed: false,
    attempts: [done],
    todos: [],
    ...patch,
  });

  it('리허설을 했으면 ④가 지금 단계, 질의응답 연습을 했으면 ④도 완료', () => {
    expect(homeSteps(home({}), 1).map((step) => step.state)).toEqual([
      'done',
      'todo',
      'done',
      'current',
    ]);
    const practiced = homeSteps(home({ qaPracticed: true }), 1);
    expect(practiced[3]).toMatchObject({ state: 'done', note: '연습했어요' });
  });

  it('발표 대본을 올렸으면 ② 발표 스크립트가 완료, 지금 단계는 그대로', () => {
    expect(homeSteps(home({ scriptImported: true }), 1).map((step) => step.state)).toEqual([
      'done',
      'done',
      'done',
      'current',
    ]);
    // 리허설 전이어도 ②만 완료로 바뀌고 지금 단계는 ③
    expect(
      homeSteps(home({ scriptImported: true, attempts: [] }), 1).map((step) => step.state),
    ).toEqual(['done', 'done', 'current', 'todo']);
    expect(homeSteps(home({ attempts: [] }), 1)[1].state).toBe('todo');
  });

  it('발표가 끝나면 한 줄 요약과 할 일이 결과 돌아보기로 바뀜', () => {
    const todos = [
      { target: 'REHEARSAL' as const, title: '리허설', text: '한 번 더', action: '리허설 하기' },
    ];
    const one = home({ todos });
    expect(homeSummary(one, true)).toBe('한 번 연습했어요. 리포트에서 연습 결과를 돌아봐요.');
    expect(homeTodoItems(one, 7, true)).toEqual([
      expect.objectContaining({ action: '리포트 보기', path: '/proposals/7/attempts/1/report' }),
    ]);
    const two = home({ attempts: [done, { ...done, attemptId: 2, attemptNo: 2 }], todos });
    expect(homeTodoItems(two, 7, true)[0].path).toBe('/proposals/7/compare');
    expect(homeTodoItems(home({ attempts: [], todos }), 7, true)).toEqual([]);
    expect(homeTodoItems(one, 7, false)).toEqual([
      expect.objectContaining({ title: '리허설', action: '리허설 하기' }),
    ]);
  });

  it('한 바퀴(리허설·질의응답)를 다 돌면 회차 비교 보기와 다음 회차 리허설을 나란히 (12/4 인서 님)', () => {
    const second = { ...done, attemptId: 2, attemptNo: 2 };
    expect(homeTodoItems(home({ qaPracticed: true, attempts: [done, second] }), 7, false)).toEqual([
      expect.objectContaining({ title: '회차 비교 보기', path: '/proposals/7/compare' }),
      expect.objectContaining({ title: '다음 회차 리허설 하기', path: '/proposals/7/rehearsal' }),
    ]);
    // 회차가 하나면 비교할 게 없어 그 회차 리포트로
    expect(homeTodoItems(home({ qaPracticed: true }), 7, false)[0]).toMatchObject({
      action: '리포트 보기',
      path: '/proposals/7/attempts/1/report',
    });
    // 질의응답을 아직 안 했으면 서버가 고른 할 일만
    expect(homeTodoItems(home({}), 7, false)).toEqual([]);
  });

  it('서버 할 일이 있으면 뒤에 붙이고, 리허설 할 일이 이미 있으면 다음 회차 리허설은 빼고, 최대 3개', () => {
    const rehearsal = {
      target: 'REHEARSAL' as const,
      title: '‘보안 인증’ 꼭 말하기',
      text: '지난 리허설에서 빠뜨린 메시지예요.',
      action: '리허설 시작',
    };
    const items = homeTodoItems(home({ qaPracticed: true, todos: [rehearsal] }), 7, false);
    expect(items.map((item) => item.title)).toEqual([
      '‘보안 인증’ 꼭 말하기',
      '연습 결과 돌아보기',
    ]);
    const many = homeTodoItems(
      home({
        qaPracticed: true,
        todos: [rehearsal, { ...rehearsal, title: '15분 안에 끝내기' }, rehearsal],
      }),
      7,
      false,
    );
    expect(many).toHaveLength(3);
  });

  it('리허설을 했는데 저장된 질의응답 리포트가 없을 때만 홈에서 리포트를 받아 둠', () => {
    expect(needsQaSync(home({}))).toBe(true);
    expect(needsQaSync(home({ qaPracticed: true }))).toBe(false);
    expect(needsQaSync(home({ attempts: [] }))).toBe(false);
    expect(needsQaSync(undefined)).toBe(false);
  });
});
