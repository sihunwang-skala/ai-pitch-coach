// src/lib/qaVoiceTransport.test.ts — 질의응답 진짜 음성 연결의 순서와 실패 처리
// 소리 장치(lib/qaAudio)·API·WebSocket은 가짜로 바꾸고, 서버에 무엇을 어떤 순서로 보냈는지와 화면에 무엇을 알렸는지로 확인
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import { getMyQuestions } from '@/api/myQuestions';
import { requestQaTicket } from '@/api/qaTicket';
import type { QaServerEvent } from '@/types/qa';
import { openQaMic, prepareQaAudio, releaseQaAudio } from './qaAudio';
import { createVoiceQaTransport, QA_MESSAGES } from './qaVoiceTransport';

vi.mock('@/api/myQuestions', () => ({ getMyQuestions: vi.fn() }));
vi.mock('@/api/qaTicket', () => ({ requestQaTicket: vi.fn() }));

// 가짜 소리 장치: 마이크는 부른 것만 적고, 스피커는 idle()을 불러야 '다 틂'이 됨
const mic = { setSending: vi.fn(), flush: vi.fn(), close: vi.fn() };
const player = {
  enqueue: vi.fn(),
  stop: vi.fn(),
  resolveIdle: (): void => undefined,
  whenIdle: vi.fn(),
};
let micChunk: (chunk: Uint8Array<ArrayBuffer>) => void = () => undefined;
vi.mock('./qaAudio', () => ({
  prepareQaAudio: vi.fn(),
  releaseQaAudio: vi.fn(),
  openQaMic: vi.fn(),
  createQaVoicePlayer: () => player,
}));

// 가짜 WebSocket: 만든 것을 sockets에 모으고, 테스트가 open·message·close를 직접 일으킴
class FakeSocket {
  static readonly OPEN = 1;
  static sockets: FakeSocket[] = [];
  readyState = 0;
  binaryType = '';
  sent: unknown[] = [];
  closeCalls = 0;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onmessage: ((event: { data: unknown }) => void) | null = null;
  readonly url: string;

  constructor(url: string) {
    this.url = url;
    FakeSocket.sockets.push(this);
  }
  send(data: unknown) {
    this.sent.push(data);
  }
  close() {
    this.closeCalls += 1;
    this.readyState = 3;
  }
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  receive(data: unknown) {
    this.onmessage?.({
      data: typeof data === 'string' || data instanceof ArrayBuffer ? data : JSON.stringify(data),
    });
  }
  // 보낸 것 중 JSON 글자만 풀어서
  commands(): unknown[] {
    return this.sent
      .filter((item) => typeof item === 'string')
      .map((item) => JSON.parse(item) as unknown);
  }
}

const PROPOSAL_ID = 7;
// 밀린 약속(Promise)들이 다 돌 때까지 기다림
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

// 연결을 시작하고 받은 신호·연결 실패 문장을 모음
function connect() {
  const events: QaServerEvent[] = [];
  const connectErrors: string[] = [];
  const transport = createVoiceQaTransport(PROPOSAL_ID);
  transport.onEvent((event) => events.push(event));
  transport.onConnectError((message) => connectErrors.push(message));
  return { transport, events, connectErrors };
}

// 연결이 열릴 때까지 진행한 뒤 그 소켓을 돌려줌
async function connectAndOpen() {
  const session = connect();
  await settle();
  const socket = FakeSocket.sockets[0];
  if (socket === undefined) throw new Error('소켓이 만들어지지 않음');
  socket.open();
  await settle();
  return { ...session, socket };
}

beforeEach(() => {
  vi.clearAllMocks();
  FakeSocket.sockets = [];
  vi.stubGlobal('WebSocket', FakeSocket);
  vi.stubEnv('VITE_QA_WS_URL', 'ws://qa.test/qa/ws/voice');
  vi.mocked(prepareQaAudio).mockResolvedValue({ state: 'running' } as AudioContext);
  vi.mocked(openQaMic).mockImplementation((_context, onChunk) => {
    micChunk = onChunk;
    return Promise.resolve(mic);
  });
  vi.mocked(getMyQuestions).mockResolvedValue([]);
  vi.mocked(requestQaTicket).mockResolvedValue({ ticket: 'T-1', expiresIn: 120 });
  player.whenIdle.mockImplementation(
    () =>
      new Promise<void>((resolve) => {
        player.resolveIdle = resolve;
      }),
  );
});

describe('연결 순서', () => {
  it('접속권으로 AUTH를 먼저 보내고, 먼저 불린 START는 연결된 뒤에 보낸다', async () => {
    const { transport } = connect();
    transport.send('START'); // 아직 연결 전
    await settle();
    const socket = FakeSocket.sockets[0];
    expect(socket?.url).toBe('ws://qa.test/qa/ws/voice');
    expect(socket?.sent).toEqual([]); // 열리기 전에는 아무것도 안 보냄
    socket?.open();
    await settle();
    expect(socket?.commands()).toEqual([{ cmd: 'AUTH', ticket: 'T-1' }, { cmd: 'START' }]);
    expect(requestQaTicket).toHaveBeenCalledWith(PROPOSAL_ID);
  });

  it('내가 추가한 질문이 있으면 START에 my_questions로 20개까지 넣는다', async () => {
    vi.mocked(getMyQuestions).mockResolvedValue(
      Array.from({ length: 23 }, (_, index) => ({ id: index, text: `질문 ${index + 1}` })),
    );
    const { transport, socket } = await connectAndOpen();
    transport.send('START');
    const start = socket.commands()[1] as { cmd: string; my_questions: string[] };
    expect(start.cmd).toBe('START');
    expect(start.my_questions).toHaveLength(20);
    expect(start.my_questions[0]).toBe('질문 1');
  });
});

describe('질문과 답변', () => {
  it("'다 읽음'은 화면에서 소리를 다 튼 뒤에 넘긴다", async () => {
    const { events, socket } = await connectAndOpen();
    socket.receive({ type: 'AGENT_SPEAKING', state: 'started' });
    socket.receive(new ArrayBuffer(4)); // AI 목소리 조각
    socket.receive({ type: 'AGENT_SPEAKING', state: 'done' });
    await settle();
    expect(player.enqueue).toHaveBeenCalledTimes(1);
    expect(events).toEqual([{ type: 'AGENT_SPEAKING', state: 'started' }]); // 아직 트는 중
    player.resolveIdle();
    await settle();
    expect(events).toEqual([
      { type: 'AGENT_SPEAKING', state: 'started' },
      { type: 'AGENT_SPEAKING', state: 'done' },
    ]);
  });

  it('START_ANSWER부터 마이크 소리를 보내고, FINISH_ANSWER는 남은 소리를 보낸 뒤에 보낸다', async () => {
    const { transport, socket } = await connectAndOpen();
    transport.send('START_ANSWER');
    expect(mic.setSending).toHaveBeenLastCalledWith(true);
    const chunk = new Uint8Array([1, 2]);
    micChunk(chunk);
    expect(socket.sent.at(-1)).toBe(chunk);

    mic.flush.mockImplementation(() => micChunk(new Uint8Array([9])));
    transport.send('FINISH_ANSWER');
    expect(mic.setSending).toHaveBeenLastCalledWith(false);
    expect(socket.sent.at(-2)).toEqual(new Uint8Array([9])); // 남은 소리가 먼저
    expect(socket.sent.at(-1)).toBe(JSON.stringify({ cmd: 'FINISH_ANSWER' }));
  });

  it('AI가 끼어들면 마이크 보내기를 끈다', async () => {
    const { events, socket } = await connectAndOpen();
    socket.receive({ type: 'AGENT_INTERJECTED', kind: 'off_topic', reason: '주제에서 벗어남' });
    await settle();
    expect(mic.setSending).toHaveBeenLastCalledWith(false);
    expect(events).toHaveLength(1);
  });

  it('모르는 신호는 화면에 넘기지 않는다', async () => {
    const { events, socket } = await connectAndOpen();
    socket.receive({ type: 'SOMETHING_NEW' });
    socket.receive('JSON이 아님');
    await settle();
    expect(events).toEqual([]);
  });
});

describe('연결 실패 (연습을 시작하지 못함)', () => {
  it('소리 장치가 안 켜지면 그 이유를 알리고 마이크는 열지 않는다', async () => {
    vi.mocked(prepareQaAudio).mockResolvedValue({ state: 'suspended' } as AudioContext);
    const { connectErrors } = connect();
    await settle();
    expect(connectErrors).toEqual([QA_MESSAGES.audio]);
    expect(openQaMic).not.toHaveBeenCalled();
  });

  it('마이크를 못 열면 마이크 안내를 알린다', async () => {
    vi.mocked(openQaMic).mockRejectedValue(new DOMException('denied', 'NotAllowedError'));
    const { connectErrors } = connect();
    await settle();
    expect(connectErrors).toEqual([QA_MESSAGES.mic]);
    expect(requestQaTicket).not.toHaveBeenCalled();
  });

  it('접속권을 못 받으면 서버가 준 문장을 그대로 알리고 마이크를 닫는다', async () => {
    vi.mocked(requestQaTicket).mockRejectedValue(
      new ApiError(409, 'QA_NEEDS_PROPOSAL', '질의응답에는 제안서가 필요해요'),
    );
    const { connectErrors, events } = connect();
    await settle();
    expect(connectErrors).toEqual(['질의응답에는 제안서가 필요해요']);
    expect(events).toEqual([]);
    expect(mic.close).toHaveBeenCalled();
    expect(releaseQaAudio).toHaveBeenCalled();
    expect(FakeSocket.sockets).toHaveLength(0);
  });

  it('연결이 열리기 전에 닫히면 연결 실패 문장을 한 번만 알린다', async () => {
    const { connectErrors } = connect();
    await settle();
    FakeSocket.sockets[0]?.onerror?.();
    FakeSocket.sockets[0]?.onclose?.();
    await settle();
    expect(connectErrors).toEqual([QA_MESSAGES.connect]);
  });
});

describe('연습 도중의 오류와 정리', () => {
  it('서버가 ERROR를 보내면 한 번만 알리고, 뒤따르는 닫힘은 다시 알리지 않는다', async () => {
    const { events, socket } = await connectAndOpen();
    const onclose = socket.onclose;
    socket.receive({ type: 'ERROR', message: '접속권이 없거나 만료됐어요' });
    await settle();
    onclose?.();
    expect(events).toEqual([{ type: 'ERROR', message: '접속권이 없거나 만료됐어요' }]);
    expect(mic.close).toHaveBeenCalled();
    expect(player.stop).toHaveBeenCalled();
  });

  it('연결이 갑자기 끊기면 끊겼다고 알린다', async () => {
    const { events, socket } = await connectAndOpen();
    socket.onclose?.();
    expect(events).toEqual([{ type: 'ERROR', message: QA_MESSAGES.dropped }]);
  });

  it('화면이 닫으면 마이크·소리·연결을 정리하고, 그 뒤의 신호와 명령은 무시한다', async () => {
    const { transport, events, socket } = await connectAndOpen();
    transport.send('END_SESSION');
    transport.close();
    expect(socket.commands().at(-1)).toEqual({ cmd: 'END_SESSION' });
    expect(socket.closeCalls).toBe(1);
    expect(mic.close).toHaveBeenCalled();
    expect(releaseQaAudio).toHaveBeenCalled();
    const sentBefore = socket.sent.length;
    transport.send('START_ANSWER');
    expect(socket.sent).toHaveLength(sentBefore);
    expect(events).toEqual([]); // 내가 닫은 것은 오류로 알리지 않음
  });

  it('연결하는 도중에 화면이 닫으면 접속권을 받은 뒤에도 연결하지 않는다', async () => {
    let giveTicket: (value: { ticket: string; expiresIn: number }) => void = () => undefined;
    vi.mocked(requestQaTicket).mockReturnValue(
      new Promise((resolve) => {
        giveTicket = resolve;
      }),
    );
    const { transport, connectErrors } = connect();
    await settle();
    transport.close();
    giveTicket({ ticket: 'T-2', expiresIn: 120 });
    await settle();
    expect(FakeSocket.sockets).toHaveLength(0);
    expect(connectErrors).toEqual([]);
  });
});
