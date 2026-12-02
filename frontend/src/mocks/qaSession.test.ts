// src/mocks/qaSession.test.ts — 가짜 음성 서버도 진짜처럼 첫 연습에만 연습 질문을 먼저 보내는지
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { QaServerEvent, QuestionStartedEvent } from '@/types/qa';
import { createMockQaTransport, mockGetQaReportStatus } from './qaSession';

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

// 질문을 듣고 답하기를 count번 되풀이하고, 받은 질문을 돌려줌
function answerQuestions(warmup: boolean, count: number): QuestionStartedEvent[] {
  const transport = createMockQaTransport({ warmup });
  const questions: QuestionStartedEvent[] = [];
  transport.onEvent((event: QaServerEvent) => {
    if (event.type === 'QUESTION_STARTED') questions.push(event);
    if (event.type === 'AGENT_SPEAKING' && event.state === 'done') transport.send('START_ANSWER');
  });
  transport.send('START');
  for (let i = 0; i < count; i += 1) {
    vi.advanceTimersByTime(5000); // 질문을 다 읽을 때까지
    transport.send('FINISH_ANSWER');
  }
  vi.advanceTimersByTime(5000);
  transport.close();
  return questions;
}

describe('가짜 음성 서버의 연습 질문', () => {
  it('첫 연습: 연습 질문 3개(마이크 확인 + 일반 2개)를 warmup: true로 먼저 하고 본 질문으로', async () => {
    expect(await mockGetQaReportStatus()).toBe('NONE');
    const questions = answerQuestions(true, 4);
    // 연습 질문 3개에 답한 뒤 본 질문(일반) → 그 답 뒤 꼬리질문
    expect(questions.map((item) => item.warmup)).toEqual([true, true, true, false, false]);
    expect(questions[3]).toMatchObject({ warmup: false, followup: false });
    expect(questions[4]).toMatchObject({ warmup: false, followup: true });
    // 본 질문에 답했으니 다음부터는 첫 연습이 아님
    expect(await mockGetQaReportStatus()).toBe('READY');
  });

  it('첫 연습이 아니면 바로 본 질문', () => {
    const questions = answerQuestions(false, 1);
    expect(questions.every((item) => !item.warmup)).toBe(true);
  });
});
