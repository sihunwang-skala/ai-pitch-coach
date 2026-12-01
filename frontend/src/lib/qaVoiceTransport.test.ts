import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import type { QaServerEvent } from '@/types/qa';
import { createVoiceTransport, type VoiceDeps, type VoiceSocket } from './qaVoiceTransport';

// 가짜 WebSocket: 보낸 것을 기록하고, 서버 쪽에서 신호·소리를 보낼 수 있음
class FakeSocket {
  sent: (string | ArrayBuffer)[] = [];
  closed = false;
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  send(data: string | ArrayBuffer) {
    this.sent.push(data);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.onopen?.(new Event('open'));
  }
  event(data: object) {
    this.onmessage?.({ data: JSON.stringify(data) } as MessageEvent);
  }
  audio(bytes: number) {
    this.onmessage?.({ data: new ArrayBuffer(bytes) } as MessageEvent);
  }
  drop() {
    this.onclose?.({} as CloseEvent);
  }
  commands() {
    return this.sent
      .filter((item): item is string => typeof item === 'string')
      .map((text) => JSON.parse(text));
  }
  frames() {
    return this.sent.filter((item) => typeof item !== 'string').length;
  }
}

function setup(
  options: { ticket?: () => Promise<string>; micFails?: boolean; myQuestions?: string[] } = {},
) {
  const socket = new FakeSocket();
  let micFrame: ((frame: ArrayBuffer) => void) | null = null;
  let drained: (() => void) | null = null;
  const log: string[] = [];
  const deps: VoiceDeps = {
    getTicket: options.ticket ?? (() => Promise.resolve('t-1')),
    openSocket: () => {
      log.push('openSocket');
      return socket as unknown as VoiceSocket;
    },
    startMic: (onFrame) => {
      if (options.micFails) return Promise.reject(new Error('NotAllowedError'));
      micFrame = onFrame;
      return Promise.resolve(() => log.push('mic stop'));
    },
    player: {
      enqueue: (data) => log.push(`play ${data.byteLength}`),
      whenDrained: () => new Promise((resolve) => (drained = resolve)),
      stop: () => log.push('player stop'),
    },
    closeAudio: () => log.push('audio close'),
  };
  const transport = createVoiceTransport(options.myQuestions ?? [], deps);
  const events: QaServerEvent[] = [];
  transport.onEvent((event) => events.push(event));
  return {
    transport,
    socket,
    events,
    log,
    micSends: () => micFrame?.(new ArrayBuffer(3200)),
    finishPlaying: () => drained?.(),
    connected: () => vi.waitFor(() => expect(log).toContain('openSocket')),
  };
}

const QUESTION = {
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

describe('createVoiceTransport', () => {
  it('연결되면 AUTH를 먼저 보내고, 연결 전에 받은 START를 내 질문과 함께 보냄', async () => {
    const qa = setup({ myQuestions: ['PM 경험은요'] });
    qa.transport.send('START'); // 3초를 다 세기 전에 연결이 안 됐을 수도 있음
    await qa.connected();
    expect(qa.socket.sent).toEqual([]);
    qa.socket.open();
    expect(qa.socket.commands()).toEqual([
      { cmd: 'AUTH', ticket: 't-1' },
      { cmd: 'START', my_questions: ['PM 경험은요'] },
    ]);
  });

  it('내 질문이 없으면 START에 my_questions를 넣지 않음', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.transport.send('START');
    expect(qa.socket.commands().at(-1)).toEqual({ cmd: 'START' });
  });

  it('"다 읽음(done)"은 화면 재생이 끝난 뒤에 넘기고, 그 뒤 신호도 순서를 지킴', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.socket.event(QUESTION);
    qa.socket.event({ type: 'AGENT_SPEAKING', state: 'started' });
    qa.socket.audio(4800);
    qa.socket.event({ type: 'AGENT_SPEAKING', state: 'done' });
    qa.socket.event({ type: 'AGENT_THINKING' });
    await vi.waitFor(() => expect(qa.events).toHaveLength(2));
    expect(qa.log).toContain('play 4800');
    await Promise.resolve();
    expect(qa.events.map((e) => e.type)).toEqual(['QUESTION_STARTED', 'AGENT_SPEAKING']); // done은 아직
    qa.finishPlaying();
    await vi.waitFor(() => expect(qa.events).toHaveLength(4));
    expect(qa.events.slice(2)).toEqual([
      { type: 'AGENT_SPEAKING', state: 'done' },
      { type: 'AGENT_THINKING' },
    ]);
  });

  it('마이크 소리는 START_ANSWER부터 FINISH_ANSWER까지만 보냄', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.micSends(); // 질문 듣는 중
    qa.transport.send('START_ANSWER');
    qa.micSends();
    qa.micSends();
    qa.transport.send('FINISH_ANSWER');
    qa.micSends();
    expect(qa.socket.frames()).toBe(2);
    expect(qa.socket.commands().map((c) => c.cmd)).toEqual([
      'AUTH',
      'START_ANSWER',
      'FINISH_ANSWER',
    ]);
  });

  it('AI가 끼어들면 그 자리에서 마이크를 멈춤', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.transport.send('START_ANSWER');
    qa.micSends();
    qa.socket.event({ type: 'AGENT_INTERJECTED', kind: 'too_long', reason: '답이 길어요' });
    qa.micSends();
    expect(qa.socket.frames()).toBe(1);
  });

  it('모르는 신호와 JSON이 아닌 글은 넘기지 않음 (화면 상태 규칙이 깨지지 않게)', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.socket.event({ type: 'SOMETHING_NEW' });
    qa.socket.onmessage?.({ data: 'not json' } as MessageEvent);
    qa.socket.event({ type: 'AGENT_THINKING' });
    await vi.waitFor(() => expect(qa.events).toEqual([{ type: 'AGENT_THINKING' }]));
  });

  it('접속권을 못 받으면 서버 문구로 오류를 알리고 연결하지 않음', async () => {
    const qa = setup({
      ticket: () =>
        Promise.reject(new ApiError(409, 'QA_NOT_READY', '먼저 발표 리허설을 끝내 주세요')),
    });
    await vi.waitFor(() =>
      expect(qa.events).toEqual([{ type: 'ERROR', message: '먼저 발표 리허설을 끝내 주세요' }]),
    );
    expect(qa.log).not.toContain('openSocket');
  });

  it('마이크를 못 켜면 오류를 알리고 연결하지 않음', async () => {
    const qa = setup({ micFails: true });
    await vi.waitFor(() => expect(qa.events.map((e) => e.type)).toEqual(['ERROR']));
    expect(qa.log).not.toContain('openSocket');
  });

  it('오류 없이 연결이 끊기면 "끊겼어요" 오류를 한 번 알리고 마이크·소리를 정리함', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.socket.drop();
    expect(qa.events).toEqual([{ type: 'ERROR', message: '음성 서버와 연결이 끊겼어요' }]);
    expect(qa.log).toEqual(expect.arrayContaining(['mic stop', 'player stop', 'audio close']));
  });

  it('서버가 오류를 보내고 끊으면 그 오류만 알림', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.socket.event({ type: 'ERROR', message: '접속권이 없거나 만료됐어요' });
    qa.socket.drop();
    await vi.waitFor(() => expect(qa.events).toHaveLength(1));
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(qa.events).toEqual([{ type: 'ERROR', message: '접속권이 없거나 만료됐어요' }]);
  });

  it('연습 끝: END_SESSION을 보낸 뒤 닫으면 소켓·마이크·소리를 정리하고 더는 신호를 넘기지 않음', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.transport.send('END_SESSION');
    qa.transport.close();
    expect(qa.socket.commands().at(-1)).toEqual({ cmd: 'END_SESSION' });
    expect(qa.socket.closed).toBe(true);
    expect(qa.log).toEqual(expect.arrayContaining(['mic stop', 'player stop', 'audio close']));
    qa.socket.event({ type: 'AGENT_THINKING' });
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(qa.events).toEqual([]);
  });

  it('연결 전에 닫으면 접속권을 나중에 받아도 마이크를 켜지 않고 연결하지 않음', async () => {
    let giveTicket: (ticket: string) => void = () => undefined;
    const qa = setup({ ticket: () => new Promise((resolve) => (giveTicket = resolve)) });
    qa.transport.close();
    giveTicket('t-1');
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(qa.log).not.toContain('openSocket');
    expect(qa.events).toEqual([]);
  });
});
