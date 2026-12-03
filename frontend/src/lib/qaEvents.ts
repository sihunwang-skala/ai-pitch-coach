// src/lib/qaEvents.ts — 음성 서버가 보낸 JSON 글자를 화면이 아는 신호(types/qa.ts)로 바꿈
// 화면의 상태 규칙(qaReducer)은 모르는 신호를 받으면 깨지므로, 모양이 맞는 것만 통과시키고 나머지는 null
import type { QaServerEvent, QuestionStartedEvent } from '@/types/qa';

const SPEAKING_STATES = ['started', 'synth_done', 'done', 'interrupted'] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function toQuestionStarted(data: Record<string, unknown>): QuestionStartedEvent {
  return {
    type: 'QUESTION_STARTED',
    text: typeof data.text === 'string' ? data.text : '',
    followup: data.followup === true,
    fu_type: typeof data.fu_type === 'string' ? data.fu_type : null,
    fu_depth: typeof data.fu_depth === 'number' ? data.fu_depth : 0,
    fu_max: typeof data.fu_max === 'number' ? data.fu_max : 3,
    interjection: data.interjection === true,
    repeat: data.repeat === true,
    warmup: data.warmup === true,
    evaluator: typeof data.evaluator === 'string' ? data.evaluator : undefined,
  };
}

export function parseQaServerEvent(raw: string): QaServerEvent | null {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(data)) return null;

  switch (data.type) {
    case 'SESSION_ENDING':
      if (typeof data.talk_id !== 'string' || !/^[A-Za-z0-9_-]{1,64}$/.test(data.talk_id))
        return null;
      if (
        data.practice === null ||
        (typeof data.practice === 'number' &&
          Number.isSafeInteger(data.practice) &&
          data.practice > 0 &&
          data.practice <= 2147483647)
      ) {
        return { type: 'SESSION_ENDING', talk_id: data.talk_id, practice: data.practice };
      }
      return null;
    case 'QUESTION_STARTED':
      return toQuestionStarted(data);
    case 'AGENT_THINKING':
      return { type: 'AGENT_THINKING' };
    case 'AGENT_SPEAKING': {
      const state = SPEAKING_STATES.find((item) => item === data.state);
      return state === undefined ? null : { type: 'AGENT_SPEAKING', state };
    }
    case 'USER_SPEAKING':
      return {
        type: 'USER_SPEAKING',
        partial: typeof data.partial === 'string' ? data.partial : '',
      };
    case 'ANSWER_COMPLETED':
      return {
        type: 'ANSWER_COMPLETED',
        text: typeof data.text === 'string' ? data.text : '',
        late: data.late === true ? true : undefined,
      };
    case 'AGENT_INTERJECTED':
      return {
        type: 'AGENT_INTERJECTED',
        kind: typeof data.kind === 'string' ? data.kind : '',
        reason: typeof data.reason === 'string' ? data.reason : '',
      };
    case 'ERROR':
      return {
        type: 'ERROR',
        message:
          typeof data.message === 'string' && data.message !== ''
            ? data.message
            : '질의응답을 이어가지 못했어요',
      };
    default:
      return null;
  }
}
