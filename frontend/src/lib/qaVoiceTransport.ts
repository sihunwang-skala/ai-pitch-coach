// src/lib/qaVoiceTransport.ts — 질의응답 음성 서버와 진짜로 연결하는 통로 (WebSocket)
// 연결 형식: ai/qa-lab/docs/QA_VOICE_PROTOCOL.md (시훈 님, 12/1)
//  1) 백엔드에서 일회용 접속권을 받음 → 2) WebSocket 연결 → 3) 첫 메시지 {"cmd":"AUTH","ticket"} → 4) 명령은 {"cmd": …} JSON
//  - 마이크: START_ANSWER부터 FINISH_ANSWER(또는 끼어들기·연습 끝)까지 16kHz PCM16을 100ms씩 보냄. 말이 없어도 계속 보냄
//  - AI 목소리: 24kHz PCM16 조각을 받아 이어서 틂
//  - 서버의 '다 읽음(AGENT_SPEAKING done)'은 소리 길이로 계산한 값이라 화면 재생보다 빠를 수 있음
//    → 화면에서 다 틀 때까지 기다렸다가 넘김 (그래야 답변 녹음이 AI 목소리 끝과 겹치지 않음)
import { ApiError } from '@/api/client';
import { getQaTicket } from '@/api/qa';
import { startMicCapture } from '@/lib/audio/micCapture';
import { StreamResampler } from '@/lib/audio/pcm';
import { PcmPlayer } from '@/lib/audio/pcmPlayer';
import type { QaTransport } from '@/lib/qaTransport';
import type { QaCommand, QaServerEvent } from '@/types/qa';

const VOICE_OUT_RATE = 24000; // AI 목소리 샘플레이트
const MIC_FRAME_SAMPLES = 1600; // 마이크를 보내는 단위: 100ms (16kHz)

// 서버가 보내는 신호 이름 (types/qa.ts). 모르는 신호는 화면 상태 규칙에 넘기지 않음 — 넘기면 상태가 깨짐
const EVENT_TYPES = new Set<string>([
  'QUESTION_STARTED',
  'AGENT_THINKING',
  'AGENT_SPEAKING',
  'USER_SPEAKING',
  'ANSWER_COMPLETED',
  'AGENT_INTERJECTED',
  'ERROR',
]);

// 접속권 요청이 응답 없이 실패함(인터넷 끊김 등). 백엔드가 답한 오류는 그 문장을 그대로 씀
const MESSAGE_START_FAILED = '서버에 연결하지 못했어요. 잠시 뒤 다시 시도해 주세요';
const MESSAGE_MIC_FAILED = '마이크를 쓸 수 없어요. 브라우저에서 마이크 권한을 허용해 주세요';
const MESSAGE_DISCONNECTED = '음성 서버와 연결이 끊겼어요';

export type VoiceSocket = Pick<WebSocket, 'send' | 'close' | 'onopen' | 'onmessage' | 'onclose'>;

export interface VoicePlayer {
  enqueue: (data: ArrayBuffer) => void;
  whenDrained: () => Promise<void>;
  stop: () => void;
}

// 바깥 세상(백엔드·WebSocket·마이크·스피커)과 닿는 부분. 시험에서는 가짜로 바꿈
export interface VoiceDeps {
  getTicket: () => Promise<string>;
  openSocket: () => VoiceSocket;
  startMic: (onFrame: (frame: ArrayBuffer) => void) => Promise<() => void>;
  player: VoicePlayer;
  closeAudio: () => void;
}

function isServerEvent(value: unknown): value is QaServerEvent {
  return (
    typeof value === 'object' &&
    value !== null &&
    'type' in value &&
    typeof value.type === 'string' &&
    EVENT_TYPES.has(value.type)
  );
}

// myQuestions: '내가 추가한 질문' 글 (START에 같이 보냄)
export function createVoiceTransport(myQuestions: string[], deps: VoiceDeps): QaTransport {
  let listener: (event: QaServerEvent) => void = () => undefined;
  let socket: VoiceSocket | null = null;
  let isOpen = false;
  let isClosed = false; // 닫았거나 오류로 끝남 → 더는 신호를 넘기지 않음
  let hasError = false; // 오류를 이미 알림 (연결이 끊겨도 두 번 알리지 않게)
  let isListening = false; // 마이크 소리를 보내는 중
  let stopMic: (() => void) | null = null;
  const waiting: string[] = []; // 연결되기 전에 받은 명령
  let events = Promise.resolve(); // 신호를 받은 순서대로 넘기는 줄 ('다 읽음'은 재생이 끝날 때까지 기다림)

  function shutdown() {
    if (isClosed) return;
    isClosed = true;
    isListening = false;
    stopMic?.();
    stopMic = null;
    deps.player.stop();
    deps.closeAudio();
    if (socket !== null) {
      socket.onclose = null;
      socket.close();
    }
  }

  function fail(message: string) {
    if (isClosed || hasError) return;
    hasError = true;
    listener({ type: 'ERROR', message });
    shutdown();
  }

  function sendText(command: object) {
    const text = JSON.stringify(command);
    if (isOpen && socket !== null) socket.send(text);
    else waiting.push(text);
  }

  function receive(event: QaServerEvent) {
    if (event.type === 'AGENT_INTERJECTED') isListening = false; // 끼어들면 바로 마이크를 멈춤
    if (event.type === 'ERROR') hasError = true; // 서버가 오류를 알리고 끊음 → '끊겼어요'를 또 알리지 않게
    events = events.then(async () => {
      if (event.type === 'AGENT_SPEAKING' && event.state === 'done')
        await deps.player.whenDrained();
      if (isClosed) return;
      listener(event);
      if (event.type === 'ERROR') shutdown();
    });
  }

  async function connect() {
    let ticket: string;
    try {
      ticket = await deps.getTicket();
    } catch (error) {
      fail(error instanceof ApiError ? error.message : MESSAGE_START_FAILED);
      return;
    }
    if (isClosed) return;
    try {
      const stop = await deps.startMic((frame) => {
        if (isListening && isOpen) socket?.send(frame);
      });
      if (isClosed) {
        stop();
        return;
      }
      stopMic = stop;
    } catch {
      fail(MESSAGE_MIC_FAILED);
      return;
    }
    const opened = deps.openSocket();
    socket = opened;
    opened.onopen = () => {
      isOpen = true;
      opened.send(JSON.stringify({ cmd: 'AUTH', ticket })); // 주소에 넣지 않음 → 접속 기록에 안 남음
      waiting.splice(0).forEach((text) => opened.send(text));
    };
    opened.onmessage = (message) => {
      if (isClosed) return;
      if (typeof message.data !== 'string') {
        deps.player.enqueue(message.data as ArrayBuffer);
        return;
      }
      try {
        const parsed: unknown = JSON.parse(message.data);
        if (isServerEvent(parsed)) receive(parsed);
      } catch {
        // JSON이 아닌 글은 무시
      }
    };
    opened.onclose = () => {
      isOpen = false;
      if (!hasError) fail(MESSAGE_DISCONNECTED);
    };
  }

  void connect();

  return {
    onEvent: (next) => {
      listener = next;
    },
    send: (command: QaCommand) => {
      if (isClosed) return;
      if (command === 'START') {
        sendText(
          myQuestions.length > 0 ? { cmd: 'START', my_questions: myQuestions } : { cmd: 'START' },
        );
        return;
      }
      isListening = command === 'START_ANSWER';
      sendText({ cmd: command });
    },
    close: () => {
      if (!isClosed) shutdown();
    },
  };
}

// 브라우저에서 쓰는 진짜 부분. AudioContext는 버튼을 누를 때 만들어야 소리가 남 (자동 재생 막기)
// 주소: 같은 도메인의 /qa/ws/voice (개발 서버는 vite.config.ts가 음성 서버로 넘김). VITE_QA_WS_URL로 바꿀 수 있음
export function createBrowserVoiceDeps(proposalId: number): VoiceDeps {
  const context = new AudioContext();
  void context.resume();
  return {
    getTicket: async () => (await getQaTicket(proposalId)).ticket,
    openSocket: () => {
      const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const url =
        import.meta.env.VITE_QA_WS_URL || `${scheme}://${window.location.host}/qa/ws/voice`;
      const ws = new WebSocket(url);
      ws.binaryType = 'arraybuffer';
      return ws;
    },
    startMic: (onFrame) => startVoiceMic(context, onFrame),
    player: new PcmPlayer(context, VOICE_OUT_RATE),
    closeAudio: () => {
      void context.close().catch(() => undefined);
    },
  };
}

// 마이크를 켜고 16kHz PCM16 100ms 덩어리로 넘김. 답변 녹음이라 잡음 제거·울림 제거를 켬 (발표 녹화와 다름)
async function startVoiceMic(
  context: AudioContext,
  onFrame: (frame: ArrayBuffer) => void,
): Promise<() => void> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const resampler = new StreamResampler(context.sampleRate);
  let frame = new Int16Array(MIC_FRAME_SAMPLES);
  let used = 0;
  try {
    const stopCapture = await startMicCapture(context, stream, (samples) => {
      const pcm = resampler.push(samples);
      for (let i = 0; i < pcm.length; i += 1) {
        frame[used] = pcm[i] ?? 0;
        used += 1;
        if (used === MIC_FRAME_SAMPLES) {
          onFrame(frame.buffer);
          frame = new Int16Array(MIC_FRAME_SAMPLES);
          used = 0;
        }
      }
    });
    return () => {
      stopCapture();
      stream.getTracks().forEach((track) => track.stop());
    };
  } catch (error) {
    stream.getTracks().forEach((track) => track.stop());
    throw error;
  }
}
