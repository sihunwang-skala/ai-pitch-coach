import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import type { QaServerEvent } from '@/types/qa';
import {
  createVoiceTransport,
  QA_MESSAGES,
  type VoiceDeps,
  type VoiceSocket,
} from './qaVoiceTransport';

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

interface SetupOptions {
  audioOn?: boolean;
  micFails?: boolean;
  myQuestions?: string[];
  ticket?: () => Promise<string>;
  connectTimeoutMs?: number;
  endAckTimeoutMs?: number;
  warmup?: boolean;
  isSingleInterviewer?: boolean;
}

function setup(options: SetupOptions = {}) {
  const socket = new FakeSocket();
  let micChunk: ((chunk: ArrayBuffer) => void) | null = null;
  let sending = false;
  let drained: (() => void) | null = null;
  const log: string[] = [];
  const deps: VoiceDeps = {
    prepareAudio: async () => {
      log.push('audio');
      return options.audioOn ?? true;
    },
    openMic: async (onChunk) => {
      log.push('mic open');
      if (options.micFails) throw new Error('NotAllowedError');
      micChunk = onChunk;
      return {
        setSending: (next) => {
          log.push(`sending ${next}`);
          sending = next;
        },
        flush: () => {
          log.push('flush');
          onChunk(new ArrayBuffer(100)); // 100ms가 안 된 남은 조각
        },
        close: () => log.push('mic close'),
      };
    },
    getMyQuestions: async () => {
      log.push('questions');
      return options.myQuestions ?? [];
    },
    getTicket: () => {
      log.push('ticket');
      return options.ticket ? options.ticket() : Promise.resolve('t-1');
    },
    openSocket: () => {
      log.push('openSocket');
      return socket as unknown as VoiceSocket;
    },
    player: {
      enqueue: (data) => log.push(`play ${data.byteLength}`),
      whenDrained: () => new Promise((resolve) => (drained = resolve)),
      stop: () => log.push('player stop'),
    },
    closeAudio: () => log.push('audio close'),
    connectTimeoutMs: options.connectTimeoutMs,
    endAckTimeoutMs: options.endAckTimeoutMs,
  };
  const transport = createVoiceTransport(deps, {
    warmup: options.warmup,
    isSingleInterviewer: options.isSingleInterviewer,
  });
  const events: QaServerEvent[] = [];
  transport.onEvent((event) => events.push(event));
  return {
    transport,
    socket,
    events,
    log,
    // 마이크가 100ms 조각을 냄 (보내기가 켜져 있을 때만 — 실제 마이크와 같음)
    micSends: () => {
      if (sending) micChunk?.(new ArrayBuffer(3200));
    },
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

describe('연결 순서', () => {
  it('한 명의 면접관을 표시하는 연습은 START에서 같은 목소리를 요청함', async () => {
    const qa = setup({ isSingleInterviewer: true });
    await qa.connected();
    qa.socket.open();
    qa.transport.send('START');
    expect(qa.socket.commands().at(-1)).toEqual({ cmd: 'START', single_interviewer: true });
  });

  it('소리 장치 → 마이크 → 내 질문 → 접속권 → 연결 (접속권은 연결 바로 앞에서)', async () => {
    const qa = setup();
    await qa.connected();
    expect(qa.log).toEqual(['audio', 'mic open', 'questions', 'ticket', 'openSocket']);
  });

  it('연결되면 AUTH를 먼저 보내고, 연결 전에 받은 START를 연결하면서 받은 내 질문과 함께 보냄', async () => {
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

  it('내 질문은 20개까지만 보내고, 없으면 START에 my_questions를 넣지 않음', async () => {
    const many = setup({ myQuestions: Array.from({ length: 25 }, (_, i) => `질문 ${i}`) });
    await many.connected();
    many.socket.open();
    many.transport.send('START');
    expect(many.socket.commands().at(-1).my_questions).toHaveLength(20);

    const none = setup();
    await none.connected();
    none.socket.open();
    none.transport.send('START');
    expect(none.socket.commands().at(-1)).toEqual({ cmd: 'START' });
  });

  it('첫 연습이면 START에 warmup: true를 붙이고, 아니면 붙이지 않음', async () => {
    const first = setup({ warmup: true, myQuestions: ['PM 경험은요'] });
    first.transport.send('START');
    await first.connected();
    first.socket.open();
    expect(first.socket.commands().at(-1)).toEqual({
      cmd: 'START',
      my_questions: ['PM 경험은요'],
      warmup: true,
    });

    const later = setup({ warmup: false });
    await later.connected();
    later.socket.open();
    later.transport.send('START');
    expect(later.socket.commands().at(-1)).toEqual({ cmd: 'START' });
  });
});

describe('질문과 답변', () => {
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

  it('마이크 소리는 START_ANSWER 뒤부터 보내고, FINISH_ANSWER는 남은 소리를 먼저 보낸 다음에 보냄', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.micSends(); // 질문 듣는 중 — 보내지 않음
    qa.transport.send('START_ANSWER');
    qa.micSends();
    qa.micSends();
    qa.transport.send('FINISH_ANSWER');
    qa.micSends(); // 답변을 끝낸 뒤 — 보내지 않음
    const kinds = qa.socket.sent.map((item) =>
      typeof item === 'string' ? JSON.parse(item).cmd : `소리 ${item.byteLength}`,
    );
    expect(kinds).toEqual([
      'AUTH',
      'START_ANSWER',
      '소리 3200',
      '소리 3200',
      '소리 100',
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
    qa.socket.event({ type: 'AGENT_SPEAKING', state: 'weird' });
    qa.socket.onmessage?.({ data: 'not json' } as MessageEvent);
    qa.socket.event({ type: 'AGENT_THINKING' });
    await vi.waitFor(() => expect(qa.events).toEqual([{ type: 'AGENT_THINKING' }]));
  });
});

describe('연결 실패 (연습을 시작하지 못함)', () => {
  it('소리 장치가 안 켜지면 그 이유를 알리고 마이크는 열지 않음', async () => {
    const qa = setup({ audioOn: false });
    await vi.waitFor(() =>
      expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.audio }]),
    );
    expect(qa.log).not.toContain('mic open');
  });

  it('마이크를 못 열면 마이크 안내를 알리고 접속권은 받지 않음', async () => {
    const qa = setup({ micFails: true });
    await vi.waitFor(() =>
      expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.mic }]),
    );
    expect(qa.log).not.toContain('ticket');
  });

  it('접속권을 못 받으면 서버 문구로 오류를 알리고 마이크를 닫고 연결하지 않음', async () => {
    const qa = setup({
      ticket: () =>
        Promise.reject(new ApiError(409, 'QA_TALK_NOT_READY', '분석이 끝난 발표가 없어요')),
    });
    await vi.waitFor(() =>
      expect(qa.events).toEqual([{ type: 'ERROR', message: '분석이 끝난 발표가 없어요' }]),
    );
    expect(qa.log).toContain('mic close');
    expect(qa.log).not.toContain('openSocket');
  });

  it('제안서가 없어 접속권을 못 받으면 정해 둔 문장으로 알림 (화면이 자료 올리기 버튼을 띄움)', async () => {
    const qa = setup({
      ticket: () =>
        Promise.reject(new ApiError(409, 'QA_NEEDS_PROPOSAL', '질의응답에는 제안서가 필요해요')),
    });
    await vi.waitFor(() =>
      expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.needsProposal }]),
    );
    expect(qa.log).not.toContain('openSocket');
  });

  it('접속권 요청이 응답 없이 실패하면(인터넷 끊김) 브라우저 문장 대신 연결 실패 문장', async () => {
    const qa = setup({ ticket: () => Promise.reject(new TypeError('Failed to fetch')) });
    await vi.waitFor(() =>
      expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.connect }]),
    );
  });

  it('연결이 열리기 전에 닫히면 "끊겼어요"가 아니라 연결 실패 문장을 한 번만 알림', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.drop();
    qa.socket.drop();
    expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.connect }]);
  });

  it('연결이 정해진 시간 안에 안 열리면 연결 실패로 보고 정리함', async () => {
    const qa = setup({ connectTimeoutMs: 20 });
    await qa.connected();
    await vi.waitFor(() =>
      expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.connect }]),
    );
    expect(qa.socket.closed).toBe(true);
    expect(qa.log).toEqual(expect.arrayContaining(['mic close', 'player stop', 'audio close']));
  });

  it('제때 열리면 시간 제한은 지나가도 아무 일 없음', async () => {
    const qa = setup({ connectTimeoutMs: 200 });
    await qa.connected();
    qa.socket.open();
    await new Promise((resolve) => setTimeout(resolve, 250));
    expect(qa.events).toEqual([]);
  });
});

describe('연습 도중의 오류와 정리', () => {
  it('오류 없이 연결이 끊기면 "끊겼어요" 오류를 한 번 알리고 마이크·소리를 정리함', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.socket.event({ type: 'AGENT_THINKING' });
    qa.socket.drop();
    qa.socket.drop();
    await vi.waitFor(() => expect(qa.events.at(-1)?.type).toBe('ERROR'));
    expect(qa.events.filter((e) => e.type === 'ERROR')).toEqual([
      { type: 'ERROR', message: QA_MESSAGES.dropped },
    ]);
    expect(qa.log).toEqual(expect.arrayContaining(['mic close', 'player stop', 'audio close']));
  });

  it('연결은 열렸는데 서버에서 아무것도 받기 전에 닫히면(접속권 거절 등) 연결 실패 문장', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.socket.drop();
    expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.connect }]);
  });

  it('화면이 신호를 처리하다 던져도 줄이 멈추지 않고 끊긴 것으로 알린 뒤 정리함', async () => {
    const qa = setup();
    const seen: string[] = [];
    qa.transport.onEvent((event) => {
      seen.push(event.type);
      if (event.type === 'QUESTION_STARTED') throw new Error('화면 오류');
    });
    await qa.connected();
    qa.socket.open();
    qa.socket.event(QUESTION);
    qa.socket.event({ type: 'AGENT_THINKING' });
    await vi.waitFor(() => expect(seen).toContain('ERROR'));
    expect(qa.socket.closed).toBe(true);
    expect(qa.log).toEqual(expect.arrayContaining(['mic close', 'player stop', 'audio close']));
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

  it('연습 끝: 마지막 소리를 보내고 마이크를 즉시 닫으며 종료 접수를 받은 뒤 소켓을 닫음', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.transport.send('START_ANSWER');
    qa.transport.send('END_SESSION');
    qa.transport.send('END_SESSION');
    expect(qa.socket.commands().filter((cmd) => cmd.cmd === 'END_SESSION')).toEqual([
      { cmd: 'END_SESSION', report_ack: true },
    ]);
    expect(qa.socket.sent.at(-2)).toBeInstanceOf(ArrayBuffer);
    expect(qa.log).toContain('mic close');
    expect(qa.socket.closed).toBe(false);
    qa.socket.event({ type: 'AGENT_SPEAKING', state: 'done' });
    qa.socket.audio(10);
    const ack = { type: 'SESSION_ENDING', talk_id: 'talk-1', practice: 2 };
    qa.socket.event(ack);
    expect(qa.socket.closed).toBe(true);
    expect(qa.log).toEqual(expect.arrayContaining(['mic close', 'player stop', 'audio close']));
    qa.socket.event({ type: 'AGENT_THINKING' });
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(qa.events).toEqual([ack]);
    expect(qa.log).not.toContain('play 10');
  });

  it('구 서버나 끊긴 연결에서 접수가 없으면 현재 회차라고 추측하지 않고 연결을 정리함', async () => {
    const qa = setup({ endAckTimeoutMs: 15 });
    await qa.connected();
    qa.socket.open();
    qa.transport.send('END_SESSION');
    qa.socket.event({ type: 'SESSION_ENDING', talk_id: 'old', practice: -1 });
    await vi.waitFor(() => expect(qa.socket.closed).toBe(true));
    expect(qa.events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.endUnconfirmed }]);
  });

  it('답변이 없어 리포트가 없는 종료도 정상 접수로 처리함', async () => {
    const qa = setup();
    await qa.connected();
    qa.socket.open();
    qa.transport.send('END_SESSION');
    qa.socket.event({ type: 'SESSION_ENDING', talk_id: 'talk-1', practice: null });
    expect(qa.events).toEqual([{ type: 'SESSION_ENDING', talk_id: 'talk-1', practice: null }]);
    expect(qa.socket.closed).toBe(true);
  });

  it('연결 전에 닫으면 접속권을 나중에 받아도 연결하지 않음', async () => {
    let giveTicket: (ticket: string) => void = () => undefined;
    const qa = setup({ ticket: () => new Promise((resolve) => (giveTicket = resolve)) });
    await vi.waitFor(() => expect(qa.log).toContain('ticket'));
    qa.transport.close();
    giveTicket('t-1');
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(qa.log).not.toContain('openSocket');
    expect(qa.events).toEqual([]);
  });
});
