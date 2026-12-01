// src/lib/qaVoiceTransport.ts — 질의응답 연습의 진짜 음성 연결 (형식: ai/qa-lab/docs/QA_VOICE_PROTOCOL.md)
// 순서: 소리 장치 켜기 → 마이크 열기 → 내가 추가한 질문 받기 → 접속권 받기 → WebSocket 연결 → AUTH → START
// 화면 → 서버: {"cmd": …} JSON 글자와 마이크 소리(PCM16 16kHz 바이너리) / 서버 → 화면: JSON 신호와 AI 목소리(PCM16 24kHz 바이너리)
import { getMyQuestions } from '@/api/myQuestions';
import { requestQaTicket } from '@/api/qaTicket';
import type { QaCommand, QaServerEvent } from '@/types/qa';
import {
  createQaVoicePlayer,
  openQaMic,
  prepareQaAudio,
  releaseQaAudio,
  type QaMic,
  type QaVoicePlayer,
} from './qaAudio';
import { parseQaServerEvent } from './qaEvents';
import type { QaTransport } from './qaTransport';

const CONNECT_TIMEOUT_MS = 10000; // 이 안에 연결이 안 열리면 실패로 봄
const MAX_MY_QUESTIONS = 20; // 서버가 받는 '내가 추가한 질문' 최대 개수

export const QA_MESSAGES = {
  audio: '소리를 켤 수 없어요. 화면을 한 번 누른 뒤 다시 시작해 주세요',
  mic: '마이크를 쓸 수 없어요. 브라우저에서 마이크 권한을 허용한 뒤 다시 시작해 주세요',
  connect: '질의응답 서버에 연결할 수 없어요. 잠시 뒤 다시 시도해 주세요',
  dropped: '음성 서버와 연결이 끊겼어요',
} as const;

// 음성 서버 주소. 따로 정하지 않으면 지금 화면과 같은 호스트의 /qa/ws/voice (배포 인그레스가 음성 서버로 보냄)
// 개발 서버에서는 Vite proxy(/qa/ws)가 내 컴퓨터의 음성 서버로 넘김
export function getQaVoiceUrl(): string {
  const configured: unknown = import.meta.env.VITE_QA_WS_URL;
  if (typeof configured === 'string' && configured !== '') return configured;
  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
  return `${scheme}://${window.location.host}/qa/ws/voice`;
}

// 연결이 열릴 때까지 기다림. 열리기 전에 오류·닫힘·시간 초과면 던짐
function openSocket(url: string): Promise<WebSocket> {
  return new Promise((resolve, reject) => {
    let socket: WebSocket;
    try {
      socket = new WebSocket(url);
    } catch {
      reject(new Error(QA_MESSAGES.connect));
      return;
    }
    socket.binaryType = 'arraybuffer';
    const fail = () => {
      clearTimeout(timer);
      socket.onopen = socket.onerror = socket.onclose = null;
      socket.close();
      reject(new Error(QA_MESSAGES.connect));
    };
    const timer = setTimeout(fail, CONNECT_TIMEOUT_MS);
    socket.onerror = fail;
    socket.onclose = fail;
    socket.onopen = () => {
      clearTimeout(timer);
      socket.onopen = socket.onerror = socket.onclose = null;
      resolve(socket);
    };
  });
}

export function createVoiceQaTransport(proposalId: number): QaTransport {
  let listener: (event: QaServerEvent) => void = () => undefined;
  let connectErrorListener: (message: string) => void = () => undefined;
  let socket: WebSocket | null = null;
  let mic: QaMic | null = null;
  let player: QaVoicePlayer | null = null;
  let myQuestions: string[] = [];
  let ready = false; // AUTH까지 보냄 → 명령을 보낼 수 있음
  let startRequested = false; // 연결이 끝나기 전에 START가 먼저 불림 → 연결되면 바로 보냄
  let closed = false; // 화면이 닫음 (끝내기·화면 떠남·실패 뒤 정리)
  let failed = false; // 오류를 이미 화면에 알림 → 뒤따라 오는 '연결 닫힘'은 다시 알리지 않음
  let queue: Promise<void> = Promise.resolve(); // 신호를 받은 순서대로 넘기려고 한 줄로 세움

  function sendJson(body: Record<string, unknown>) {
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(body));
  }

  // 마이크·스피커·연결을 모두 정리함. 여러 번 불러도 됨
  function cleanup() {
    closed = true;
    ready = false;
    mic?.close();
    mic = null;
    player?.stop();
    player = null;
    if (socket !== null) {
      socket.onmessage = socket.onclose = socket.onerror = null;
      socket.close();
      socket = null;
    }
    releaseQaAudio();
  }

  // 연결하다 실패함 (연습을 시작하지 못함)
  function failConnect(message: string) {
    if (closed || failed) return;
    failed = true;
    cleanup();
    connectErrorListener(message);
  }

  // 연습 도중에 끊김
  function failSession(message: string) {
    if (closed || failed) return;
    failed = true;
    cleanup();
    listener({ type: 'ERROR', message });
  }

  async function handleEvent(event: QaServerEvent) {
    if (closed) return;
    if (event.type === 'ERROR') {
      failSession(event.message);
      return;
    }
    // AI가 끼어들면 마이크 소리를 그만 보냄 (형식 문서 3절)
    if (event.type === 'AGENT_INTERJECTED') mic?.setSending(false);
    // '다 읽음'은 서버가 소리 길이로 계산해 보냄 → 화면에서 실제로 다 틀 때까지 기다렸다가 넘김
    // (먼저 넘기면 질문이 아직 들리는데 답변 차례가 되고, 마이크에 AI 목소리가 들어감)
    if (event.type === 'AGENT_SPEAKING' && event.state === 'done') await player?.whenIdle();
    // 기다리는 사이에 화면이 닫았으면 넘기지 않음 (이 사이에 다른 함수가 closed를 바꿈)
    if (isClosed()) return;
    listener(event);
  }

  function isClosed(): boolean {
    return closed;
  }

  function handleMessage(message: MessageEvent<unknown>) {
    if (message.data instanceof ArrayBuffer) {
      player?.enqueue(message.data); // AI 목소리 조각
      return;
    }
    if (typeof message.data !== 'string') return;
    const event = parseQaServerEvent(message.data);
    if (event === null) return; // 모르는 신호는 버림
    queue = queue.then(() => handleEvent(event));
  }

  function sendStart() {
    sendJson(
      myQuestions.length > 0 ? { cmd: 'START', my_questions: myQuestions } : { cmd: 'START' },
    );
  }

  async function connect() {
    try {
      const context = await prepareQaAudio();
      if (isClosed()) return;
      if (context.state !== 'running') throw new Error(QA_MESSAGES.audio);
      player = createQaVoicePlayer(context);

      let openedMic: QaMic;
      try {
        openedMic = await openQaMic(context, (chunk) => {
          if (socket?.readyState === WebSocket.OPEN) socket.send(chunk);
        });
      } catch {
        throw new Error(QA_MESSAGES.mic);
      }
      if (isClosed()) {
        openedMic.close();
        return;
      }
      mic = openedMic;

      const questions = await getMyQuestions(proposalId);
      if (isClosed()) return;
      myQuestions = questions.map((item) => item.text).slice(0, MAX_MY_QUESTIONS);

      // 접속권은 120초 안에 한 번만 쓸 수 있어서 연결 바로 앞에서 받음
      const { ticket } = await requestQaTicket(proposalId);
      if (isClosed()) return;

      const opened = await openSocket(getQaVoiceUrl());
      if (isClosed()) {
        opened.close();
        return;
      }
      socket = opened;
      opened.onmessage = handleMessage;
      opened.onerror = () => failSession(QA_MESSAGES.dropped);
      opened.onclose = () => failSession(QA_MESSAGES.dropped);
      sendJson({ cmd: 'AUTH', ticket });
      ready = true;
      if (startRequested) sendStart();
    } catch (error) {
      // 서버가 준 문장(ApiError)과 위에서 정한 문장은 그대로, 그 밖에는 연결 실패 문장
      const message = error instanceof Error ? error.message : '';
      failConnect(message === '' ? QA_MESSAGES.connect : message);
    }
  }

  void connect();

  function send(command: QaCommand) {
    if (closed) return;
    if (command === 'START') {
      startRequested = true;
      if (ready) sendStart();
      return;
    }
    if (command === 'START_ANSWER') {
      sendJson({ cmd: 'START_ANSWER' });
      mic?.setSending(true);
      return;
    }
    if (command === 'FINISH_ANSWER') {
      mic?.flush(); // 100ms가 안 돼 남아 있던 마지막 소리까지 보낸 뒤에
      mic?.setSending(false);
      sendJson({ cmd: 'FINISH_ANSWER' });
      return;
    }
    sendJson({ cmd: 'END_SESSION' });
  }

  return {
    onEvent: (next) => {
      listener = next;
    },
    onConnectError: (next) => {
      connectErrorListener = next;
    },
    send,
    close: cleanup,
  };
}
