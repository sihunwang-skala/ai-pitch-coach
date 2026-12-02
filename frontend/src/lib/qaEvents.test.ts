// src/lib/qaEvents.test.ts — 음성 서버가 보낸 글자를 화면 신호로 바꾸기 (모르는 것은 버림)
import { describe, expect, it } from 'vitest';
import { parseQaServerEvent } from './qaEvents';

describe('parseQaServerEvent', () => {
  it('질문 시작 신호를 그대로 읽는다 (연습 질문 표시 warmup 포함)', () => {
    const raw = JSON.stringify({
      type: 'QUESTION_STARTED',
      text: '보안은 어떻게 하나요',
      followup: true,
      fu_type: '검증',
      fu_depth: 2,
      fu_max: 3,
      interjection: false,
      repeat: false,
      warmup: true,
      evaluator: 'security',
    });
    expect(parseQaServerEvent(raw)).toEqual({
      type: 'QUESTION_STARTED',
      text: '보안은 어떻게 하나요',
      followup: true,
      fu_type: '검증',
      fu_depth: 2,
      fu_max: 3,
      interjection: false,
      repeat: false,
      warmup: true,
      evaluator: 'security',
    });
  });

  it('질문 시작 신호에 칸이 빠져 있으면 기본값으로 채운다', () => {
    expect(parseQaServerEvent('{"type":"QUESTION_STARTED"}')).toEqual({
      type: 'QUESTION_STARTED',
      text: '',
      followup: false,
      fu_type: null,
      fu_depth: 0,
      fu_max: 3,
      interjection: false,
      repeat: false,
      warmup: false,
      evaluator: undefined,
    });
  });

  it('말하는 중 신호는 아는 상태만 받는다', () => {
    expect(parseQaServerEvent('{"type":"AGENT_SPEAKING","state":"done"}')).toEqual({
      type: 'AGENT_SPEAKING',
      state: 'done',
    });
    expect(parseQaServerEvent('{"type":"AGENT_SPEAKING","state":"paused"}')).toBeNull();
  });

  it('오류 신호에 문장이 없으면 기본 문장을 넣는다', () => {
    expect(parseQaServerEvent('{"type":"ERROR","message":"접속권이 없어요"}')).toEqual({
      type: 'ERROR',
      message: '접속권이 없어요',
    });
    expect(parseQaServerEvent('{"type":"ERROR"}')).toEqual({
      type: 'ERROR',
      message: '질의응답을 이어가지 못했어요',
    });
  });

  it('모르는 신호 · JSON이 아닌 글 · 객체가 아닌 값은 버린다', () => {
    expect(parseQaServerEvent('{"type":"SOMETHING_NEW"}')).toBeNull();
    expect(parseQaServerEvent('안녕')).toBeNull();
    expect(parseQaServerEvent('[1,2]')).toBeNull();
    expect(parseQaServerEvent('null')).toBeNull();
  });
});
