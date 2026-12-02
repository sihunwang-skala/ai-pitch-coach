import { describe, expect, it } from 'vitest';
import type { QaServerEvent } from '@/types/qa';
import { getEnding, INITIAL_QA_STATE, qaReducer, type QaAction, type QaState } from './qaSession';

const QUESTION: QaServerEvent = {
  type: 'QUESTION_STARTED',
  text: '근거는요',
  followup: false,
  fu_type: null,
  fu_depth: 0,
  fu_max: 3,
  interjection: false,
  repeat: false,
  evaluator: 'tech',
};

function run(actions: QaAction[]): QaState {
  return actions.reduce(qaReducer, INITIAL_QA_STATE);
}

describe('getEnding', () => {
  it('오류 없이 끝내면 finished', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START' },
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
      { type: 'LOCAL_START' },
      { type: 'AGENT_THINKING' },
      { type: 'ERROR', message: '접속권이 없거나 만료됐어요' },
    ]);
    expect(getEnding(duringCountdown)).toBe('notStarted');
    expect(getEnding(afterStart)).toBe('notStarted');
  });

  it('질문을 받은 뒤 오류면 interrupted', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START' },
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

describe('첫 질문 전 목소리 안내', () => {
  it('질문을 받기 전에 AI가 말하면 안내 중이고, 다 말하면 답할 차례가 아니라 질문을 기다림', () => {
    const guiding = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START' },
      { type: 'AGENT_SPEAKING', state: 'started' },
    ]);
    expect(guiding.phase).toBe('guiding');
    expect(qaReducer(guiding, { type: 'AGENT_SPEAKING', state: 'done' }).phase).toBe('thinking');
  });

  it('질문을 받은 뒤에 AI가 말하는 것은 안내가 아님 — 다 읽으면 답할 차례', () => {
    const state = run([
      { type: 'LOCAL_COUNTDOWN' },
      { type: 'LOCAL_START' },
      QUESTION,
      { type: 'AGENT_SPEAKING', state: 'started' },
    ]);
    expect(state.phase).toBe('asking');
    expect(qaReducer(state, { type: 'AGENT_SPEAKING', state: 'done' }).phase).toBe('answering');
  });
});
