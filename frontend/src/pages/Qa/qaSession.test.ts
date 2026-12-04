import { describe, expect, it } from 'vitest';
import type { QaServerEvent } from '@/types/qa';
import {
  getEnding,
  INITIAL_QA_STATE,
  isPracticeRunning,
  isTimeShort,
  qaReducer,
  shouldEndOnTimeUp,
  shouldWarmUp,
  type QaAction,
  type QaState,
} from './qaSession';

const QUESTION: QaServerEvent = {
  type: 'QUESTION_STARTED',
  text: '근거는요',
  followup: false,
  fu_type: null,
  fu_depth: 0,
  fu_max: 3,
  interjection: false,
  repeat: false,
  warmup: false,
  evaluator: 'tech',
};

// 연습 질문 (첫 연습에만, 위원은 business로 옴)
const WARMUP_QUESTION: QaServerEvent = { ...QUESTION, warmup: true, evaluator: 'business' };

function run(actions: QaAction[]): QaState {
  return actions.reduce(qaReducer, INITIAL_QA_STATE);
}

describe('getEnding', () => {
  it('종료 접수 전에는 리포트를 열지 않고 접수한 현재 회차만 가리킨다', () => {
    const pending = run([QUESTION, { type: 'LOCAL_END_PENDING' }]);
    expect(pending.phase).toBe('ending');
    expect(pending.reportTarget).toBeNull();
    const receipt = qaReducer(pending, { type: 'SESSION_ENDING', talk_id: 'talk-a', practice: 3 });
    expect(receipt.phase).toBe('ended');
    expect(receipt.reportTarget).toEqual({ talkId: 'talk-a', practice: 3 });
    expect(qaReducer(receipt, { type: 'LOCAL_COUNTDOWN' }).reportTarget).toBeNull();
    expect(
      qaReducer(pending, { type: 'SESSION_ENDING', talk_id: 'talk-a', practice: null })
        .reportTarget,
    ).toBeNull();
  });

  it('오류 없이 끝내면 finished', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START', warmup: false },
      QUESTION,
      { type: 'LOCAL_END' },
    ]);
    expect(getEnding(state)).toBe('finished');
  });

  it('첫 질문을 받기 전에 오류(접속권·마이크·연결)면 notStarted', () => {
    const duringCountdown = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'ERROR', message: '질의응답에는 제안서가 필요해요' },
    ]);
    const afterStart = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START', warmup: false },
      { type: 'AGENT_THINKING' },
      { type: 'ERROR', message: '접속권이 없거나 만료됐어요' },
    ]);
    expect(getEnding(duringCountdown)).toBe('notStarted');
    expect(getEnding(afterStart)).toBe('notStarted');
  });

  it('질문을 받은 뒤 오류면 interrupted', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START', warmup: false },
      QUESTION,
      { type: 'AGENT_SPEAKING', state: 'done' },
      { type: 'ERROR', message: '음성 서버와 연결이 끊겼어요' },
    ]);
    expect(getEnding(state)).toBe('interrupted');
  });

  it('다시 연습하기(3초 세기)를 누르면 지난 오류가 지워짐', () => {
    const failed = run([{ type: 'LOCAL_COUNTDOWN' }, { type: 'ERROR', message: 'x' }]);
    expect(getEnding(qaReducer(failed, { type: 'LOCAL_COUNTDOWN' }))).toBe('finished');
  });
});

describe('질문을 다 읽으면', () => {
  it('질문을 받은 뒤 AI가 다 읽으면 답할 차례', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START', warmup: false },
      QUESTION,
      { type: 'AGENT_SPEAKING', state: 'started' },
    ]);
    expect(state.phase).toBe('asking');
    expect(qaReducer(state, { type: 'AGENT_SPEAKING', state: 'done' }).phase).toBe('answering');
  });
});

describe('연습 질문 (첫 연습)', () => {
  it('리포트가 NONE(끝낸 연습 없음)일 때만 연습 질문을 받음', () => {
    expect(shouldWarmUp('NONE')).toBe(true);
    expect(shouldWarmUp('READY')).toBe(false);
    expect(shouldWarmUp('GRADING')).toBe(false);
    expect(shouldWarmUp('FAILED')).toBe(false);
  });

  it('연습 질문 동안은 안내 단계 — 시간을 세지 않고, 질문 수·답변 수·평가위원에 넣지 않음', () => {
    const started = run([{ type: 'LOCAL_COUNTDOWN' }, { type: 'LOCAL_START', warmup: true }]);
    expect(started.warmup).toBe(true);
    expect(isPracticeRunning(started)).toBe(false); // 첫 연습 질문이 오기 전부터 시간을 세지 않음

    const asking = qaReducer(started, WARMUP_QUESTION);
    expect(asking).toMatchObject({ phase: 'asking', warmup: true, questionNo: 0, kind: null });
    expect(asking.evaluator).toBeNull();

    const answering = qaReducer(asking, { type: 'AGENT_SPEAKING', state: 'done' });
    expect(answering.phase).toBe('answering'); // 연습 질문도 똑같이 답함
    expect(isPracticeRunning(answering)).toBe(false);

    const afterAnswer = [
      { type: 'LOCAL_FINISH_ANSWER' } as const,
      { type: 'ANSWER_COMPLETED', text: '안녕하세요' } as const,
    ].reduce(qaReducer, answering);
    expect(afterAnswer.answeredCount).toBe(0);
    expect(isPracticeRunning(afterAnswer)).toBe(false); // 본 질문을 기다리는 동안에도 세지 않음
  });

  it('본 질문(warmup: false)이 오면 안내가 끝나고 전처럼 셈', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START', warmup: true },
      WARMUP_QUESTION,
      { type: 'AGENT_SPEAKING', state: 'done' },
      { type: 'LOCAL_FINISH_ANSWER' },
      { type: 'ANSWER_COMPLETED', text: '안녕하세요' },
      QUESTION,
    ]);
    expect(state).toMatchObject({
      warmup: false,
      questionNo: 1,
      kind: 'normal',
      evaluator: 'tech',
    });
    expect(isPracticeRunning(state)).toBe(true);
    const answered = [
      { type: 'AGENT_SPEAKING', state: 'done' } as const,
      { type: 'LOCAL_FINISH_ANSWER' } as const,
      { type: 'ANSWER_COMPLETED', text: '근거는 이래요' } as const,
    ].reduce(qaReducer, state);
    expect(answered.answeredCount).toBe(1);
  });

  it('연습 질문을 달라고 했는데 서버가 바로 본 질문을 보내도 전처럼 진행', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START', warmup: true },
      QUESTION,
    ]);
    expect(state.warmup).toBe(false);
    expect(isPracticeRunning(state)).toBe(true);
  });

  it('연습 질문 중에 오류(마이크가 계속 안 들림 등)면 시작하지 못한 것', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START', warmup: true },
      WARMUP_QUESTION,
      { type: 'ERROR', message: '세 번 연속 답변을 듣지 못했어요' },
    ]);
    expect(getEnding(state)).toBe('notStarted');
  });
});

describe('시간이 다 됐을 때', () => {
  const base: QaState = { ...INITIAL_QA_STATE, warmup: false };

  it('AI 평가위원이 말하는 중이면 끝내지 않고 기다린다', () => {
    expect(shouldEndOnTimeUp({ ...base, phase: 'asking' }, true)).toBe(false);
  });

  it('말이 끝나 답하는 차례가 되면 끝낸다', () => {
    expect(shouldEndOnTimeUp({ ...base, phase: 'answering' }, true)).toBe(true);
    expect(shouldEndOnTimeUp({ ...base, phase: 'thinking' }, true)).toBe(true);
  });

  it('시간이 남았거나 연습 중이 아니면 끝내지 않는다', () => {
    expect(shouldEndOnTimeUp({ ...base, phase: 'answering' }, false)).toBe(false);
    expect(shouldEndOnTimeUp({ ...base, phase: 'ended' }, true)).toBe(false);
    expect(shouldEndOnTimeUp({ ...base, phase: 'answering', warmup: true }, true)).toBe(false);
  });

  it('남은 시간이 1분 밑이면 빨간색으로 보일 때다', () => {
    expect(isTimeShort(60)).toBe(false);
    expect(isTimeShort(59)).toBe(true);
    expect(isTimeShort(0)).toBe(true);
  });
});
