// src/lib/qaVoiceTransport.ts — 질의응답 음성 서버와 진짜로 연결하는 통로 (WebSocket)
// 연결 형식: ai/qa-lab/docs/QA_VOICE_PROTOCOL.md (시훈 님, 12/1)
// 순서: 소리 장치 켜졌는지 → 마이크 열기 → 내가 추가한 질문 받기 → 접속권 받기 → WebSocket 연결 → AUTH → START
//  - 접속권은 120초 안에 한 번만 쓸 수 있어서 연결 바로 앞에서 받음 (마이크를 못 열면 받지 않음)
//  - 연결이 10초 안에 안 열리면 실패로 봄
//  - 마이크: START_ANSWER부터 FINISH_ANSWER(또는 끼어들기·연습 끝)까지 16kHz PCM16을 100ms씩 보냄. 말이 없어도 계속 보냄
//    FINISH_ANSWER는 100ms가 안 돼 남아 있던 마지막 소리를 먼저 보낸 다음에 보냄
//  - AI 목소리: 24kHz PCM16 조각을 받아 이어서 틂
//  - 서버의 '다 읽음(AGENT_SPEAKING done)'은 소리 길이로 계산한 값이라 화면 재생보다 빠를 수 있음
//    → 화면에서 다 틀 때까지 기다렸다가 넘김 (그래야 답변 녹음이 AI 목소리 끝과 겹치지 않음)
import { ApiError } from '@/api/client';
import { getMyQuestions } from '@/api/myQuestions';
import { getQaTicket } from '@/api/qa';
import { startMicCapture } from '@/lib/audio/micCapture';
import { requestQaMic } from '@/lib/audio/micDevices';
import { ByteChunker, Downsampler, floatToPcm16 } from '@/lib/audio/pcm';
import { PcmPlayer, REST_POSE, type SpeechPose } from '@/lib/audio/pcmPlayer';
import { parseQaServerEvent } from '@/lib/qaEvents';
import type { QaTransport } from '@/lib/qaTransport';
import type { QaCommand, QaServerEvent } from '@/types/qa';

const VOICE_OUT_RATE = 24000; // AI 목소리 샘플레이트
const MIC_CHUNK_BYTES = 3200; // 마이크를 보내는 단위: 100ms (16kHz PCM16). 서버는 한 번에 64,000바이트까지 받음
const CONNECT_TIMEOUT_MS = 10000; // 이 안에 연결이 안 열리면 실패로 봄
const END_ACK_TIMEOUT_MS = 10000;
const MAX_MY_QUESTIONS = 20; // 서버가 받는 '내가 추가한 질문' 최대 개수

// 통로가 정한 오류 문장. 백엔드가 답한 오류(ApiError)는 그 문장을 그대로 씀
export const QA_MESSAGES = {
  audio: '소리를 켤 수 없어요. 화면을 한 번 누른 뒤 다시 시작해 주세요',
  mic: '마이크를 쓸 수 없어요. 브라우저에서 마이크 권한을 허용한 뒤 다시 시작해 주세요',
  connect: '질의응답 서버에 연결할 수 없어요. 잠시 뒤 다시 시도해 주세요',
  dropped: '음성 서버와 연결이 끊겼어요',
  endUnconfirmed:
    '이번 연습의 종료 접수를 확인하지 못했어요. 제안 홈에서 최근 리포트를 확인해 주세요.',
  // 접속권 API 409 QA_NEEDS_PROPOSAL — 연습 화면이 이 문장일 때 자료 올리기 버튼을 보여 줌 (서버 문장과 같은 뜻)
  // Q&A 서버 #272부터는 제안서 없이도 시작해서 더는 오지 않음. 백엔드에 코드가 남아 있어 안전망으로만 둠
  needsProposal: '질의응답에는 제안서가 필요해요. 자료 올리기에서 제안서를 올려 주세요',
} as const;

// 연결하는 도중에 통로가 정한 문장으로 멈출 때 (그 밖의 오류는 '연결할 수 없어요'로 바꿈 — 브라우저 문장이 보이지 않게)
class VoiceStartError extends Error {}

export type VoiceSocket = Pick<WebSocket, 'send' | 'close' | 'onopen' | 'onmessage' | 'onclose'>;

export interface VoicePlayer {
  readSpeechPose?: () => SpeechPose;
  enqueue: (data: ArrayBuffer) => void;
  whenDrained: () => Promise<void>;
  stop: () => void;
}

export interface VoiceMic {
  setSending: (sending: boolean) => void; // 켜면 그때부터의 소리만 보냄 (꺼져 있던 동안의 소리는 버림)
  flush: () => void; // 100ms가 안 돼 남아 있던 마지막 조각을 보냄 (답변을 끝낼 때)
  close: () => void;
}

// 바깥 세상(소리 장치·마이크·백엔드·WebSocket·스피커)과 닿는 부분. 시험에서는 가짜로 바꿈
export interface VoiceDeps {
  prepareAudio: () => Promise<boolean>; // 소리 장치가 켜졌는지 (브라우저가 막으면 false)
  openMic: (onChunk: (chunk: ArrayBuffer) => void) => Promise<VoiceMic>;
  getMyQuestions: () => Promise<string[]>;
  getTicket: () => Promise<string>;
  openSocket: () => VoiceSocket;
  player: VoicePlayer;
  closeAudio: () => void;
  connectTimeoutMs?: number;
  endAckTimeoutMs?: number;
}

// start.warmup: 첫 연습이면 true → START에 warmup: true를 붙여 본 질문 전에 연습 질문을 받음
export function createVoiceTransport(
  deps: VoiceDeps,
  start: { warmup?: boolean; isSingleInterviewer?: boolean } = {},
): QaTransport {
  let listener: (event: QaServerEvent) => void = () => undefined;
  let socket: VoiceSocket | null = null;
  let mic: VoiceMic | null = null;
  let myQuestions: string[] = [];
  let isOpen = false;
  let hasHeard = false; // 서버에서 무엇이든 받았는지 — 받기 전에 닫히면(접속권 거절 등) 연습을 시작하지 못한 것
  let isClosed = false; // 닫았거나 오류로 끝남 → 더는 신호를 넘기지 않음
  let hasError = false; // 오류를 이미 알림 (연결이 끊겨도 두 번 알리지 않게)
  let openTimer: ReturnType<typeof setTimeout> | null = null;
  let endTimer: ReturnType<typeof setTimeout> | null = null;
  let capturing = false;
  let startPending = false; // 연결되기 전에 START를 받음 → 열리면 (연결하면서 받은 내 질문과 함께) 보냄
  const waiting: string[] = []; // 연결되기 전에 받은 그 밖의 명령
  let events = Promise.resolve(); // 신호를 받은 순서대로 넘기는 줄 ('다 읽음'은 재생이 끝날 때까지 기다림)

  function shutdown() {
    if (isClosed) return;
    isClosed = true;
    if (openTimer !== null) clearTimeout(openTimer);
    if (endTimer !== null) clearTimeout(endTimer);
    mic?.close();
    mic = null;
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
    try {
      listener({ type: 'ERROR', message });
    } finally {
      shutdown(); // 알리다가 화면 쪽에서 오류가 나도 마이크·소리·연결은 꼭 정리
    }
  }

  function sendText(command: object) {
    const text = JSON.stringify(command);
    if (isOpen && socket !== null) socket.send(text);
    else waiting.push(text);
  }

  function startCommand(): object {
    return {
      cmd: 'START',
      ...(start.isSingleInterviewer && { single_interviewer: true }),
      ...(myQuestions.length > 0 && { my_questions: myQuestions }),
      ...(start.warmup === true && { warmup: true }),
    };
  }

  function receive(event: QaServerEvent) {
    if (event.type === 'SESSION_ENDING') {
      if (endTimer === null) return;
      try {
        listener(event);
      } finally {
        shutdown();
      }
      return;
    }
    if (endTimer !== null) {
      if (event.type === 'ERROR') fail(event.message);
      return;
    }
    if (event.type === 'AGENT_INTERJECTED') {
      capturing = false;
      mic?.setSending(false);
    }
    if (event.type === 'ERROR') hasError = true; // 서버가 오류를 알리고 끊음 → '끊겼어요'를 또 알리지 않게
    events = events
      .then(async () => {
        if (event.type === 'AGENT_SPEAKING' && event.state === 'done') {
          await deps.player.whenDrained();
        }
        if (isClosed || endTimer !== null) return;
        listener(event);
        if (event.type === 'ERROR') shutdown();
      })
      .catch(() => {
        // 화면이 신호를 처리하다 던지면 줄이 실패한 채 남아 뒤 신호가 조용히 사라짐 → 끊긴 것으로 알리고 정리 (#168 승민 님)
        hasError = false;
        try {
          fail(QA_MESSAGES.dropped);
        } catch {
          // 알리기마저 실패해도 정리는 fail 안에서 끝남
        }
      });
  }

  function openSocket(ticket: string) {
    const opened = deps.openSocket();
    socket = opened;
    openTimer = setTimeout(
      () => fail(QA_MESSAGES.connect),
      deps.connectTimeoutMs ?? CONNECT_TIMEOUT_MS,
    );
    opened.onopen = () => {
      if (openTimer !== null) clearTimeout(openTimer);
      isOpen = true;
      opened.send(JSON.stringify({ cmd: 'AUTH', ticket })); // 주소에 넣지 않음 → 접속 기록에 안 남음
      if (startPending) opened.send(JSON.stringify(startCommand()));
      startPending = false;
      waiting.splice(0).forEach((text) => opened.send(text));
    };
    opened.onmessage = (message) => {
      if (isClosed) return;
      hasHeard = true;
      if (typeof message.data !== 'string') {
        if (endTimer === null) deps.player.enqueue(message.data as ArrayBuffer);
        return;
      }
      const event = parseQaServerEvent(message.data);
      if (event !== null) receive(event); // 모르는 신호는 버림
    };
    opened.onclose = () => {
      if (openTimer !== null) clearTimeout(openTimer);
      isOpen = false;
      // 서버에서 아무것도 받기 전에 닫히면(열리지 않음·접속권 거절) '연결할 수 없어요', 연습 도중이면 '끊겼어요'
      if (!hasError)
        fail(
          endTimer !== null
            ? QA_MESSAGES.endUnconfirmed
            : hasHeard
              ? QA_MESSAGES.dropped
              : QA_MESSAGES.connect,
        );
    };
  }

  async function connect() {
    try {
      if (!(await deps.prepareAudio())) throw new VoiceStartError(QA_MESSAGES.audio);
      if (isClosed) return;
      let opened: VoiceMic;
      try {
        opened = await deps.openMic((chunk) => {
          if (isOpen) socket?.send(chunk);
        });
      } catch {
        throw new VoiceStartError(QA_MESSAGES.mic);
      }
      if (isClosed) {
        opened.close();
        return;
      }
      mic = opened;
      myQuestions = (await deps.getMyQuestions()).slice(0, MAX_MY_QUESTIONS);
      if (isClosed) return;
      const ticket = await deps.getTicket();
      if (isClosed) return;
      openSocket(ticket);
    } catch (error) {
      if (error instanceof ApiError && error.code === 'QA_NEEDS_PROPOSAL') {
        fail(QA_MESSAGES.needsProposal);
      } else if (error instanceof ApiError || error instanceof VoiceStartError) fail(error.message);
      else fail(QA_MESSAGES.connect); // 응답 없이 실패함 (인터넷 끊김 등)
    }
  }

  void connect();

  return {
    readSpeechPose: () => deps.player.readSpeechPose?.() ?? REST_POSE,
    onEvent: (next) => {
      listener = next;
    },
    send: (command: QaCommand) => {
      if (isClosed || endTimer !== null) return;
      if (command === 'START') {
        if (isOpen) sendText(startCommand());
        else startPending = true;
        return;
      }
      if (command === 'START_ANSWER') {
        sendText({ cmd: command });
        capturing = true;
        mic?.setSending(true);
        return;
      }
      if (capturing) mic?.flush(); // 종료를 누른 경우도 마지막 100ms 미만의 소리를 먼저 보냄
      capturing = false;
      mic?.setSending(false);
      if (command === 'END_SESSION') {
        mic?.close();
        mic = null;
        deps.player.stop();
        endTimer = setTimeout(
          () => fail(QA_MESSAGES.endUnconfirmed),
          deps.endAckTimeoutMs ?? END_ACK_TIMEOUT_MS,
        );
        sendText({ cmd: command, report_ack: true });
        return;
      }
      sendText({ cmd: command });
    },
    close: () => {
      if (!isClosed) shutdown();
    },
  };
}

// 브라우저에서 쓰는 진짜 부분. AudioContext는 버튼을 누를 때 만들어야 소리가 남 (자동 재생 막기)
// 주소: 같은 도메인의 /qa/ws/voice (개발 서버는 vite.config.ts가 음성 서버로 넘김). VITE_QA_WS_URL로 바꿀 수 있음
// micDeviceId: 마이크 확인 창에서 고른 마이크 (없으면 브라우저 기본 마이크)
export function createBrowserVoiceDeps(proposalId: number, micDeviceId?: string): VoiceDeps {
  const context = new AudioContext();
  const resuming = context.resume().catch(() => undefined);
  return {
    prepareAudio: async () => {
      await resuming;
      return context.state === 'running';
    },
    openMic: (onChunk) => openVoiceMic(context, onChunk, micDeviceId),
    getMyQuestions: async () => (await getMyQuestions(proposalId)).map((item) => item.text),
    getTicket: async () => (await getQaTicket(proposalId)).ticket,
    openSocket: () => {
      const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const url =
        import.meta.env.VITE_QA_WS_URL || `${scheme}://${window.location.host}/qa/ws/voice`;
      const ws = new WebSocket(url);
      ws.binaryType = 'arraybuffer';
      return ws;
    },
    player: new PcmPlayer(context, VOICE_OUT_RATE),
    closeAudio: () => {
      void context.close().catch(() => undefined);
    },
  };
}

// 마이크를 열고, 보내기가 켜져 있는 동안 16kHz PCM16을 100ms씩 onChunk로 넘김
// 설정(잡음 제거·울림 제거)은 마이크 확인 창과 같음(micDevices). 고른 마이크가 빠졌으면 기본 마이크로 엶
async function openVoiceMic(
  context: AudioContext,
  onChunk: (chunk: ArrayBuffer) => void,
  deviceId: string | undefined,
): Promise<VoiceMic> {
  const stream = await requestQaMic(navigator.mediaDevices, deviceId);
  let downsampler = new Downsampler(context.sampleRate);
  const chunker = new ByteChunker(MIC_CHUNK_BYTES);
  let sending = false;
  try {
    const stopCapture = await startMicCapture(context, stream, (samples) => {
      if (!sending) return;
      chunker
        .push(floatToPcm16(downsampler.push(samples)))
        .forEach((chunk) => onChunk(chunk.buffer));
    });
    return {
      setSending: (next) => {
        if (next && !sending) {
          // 지난 답변의 남은 조각이 섞이지 않게
          chunker.clear();
          downsampler = new Downsampler(context.sampleRate);
        }
        sending = next;
      },
      flush: () => {
        const rest = chunker.flush();
        if (rest !== null) onChunk(rest.buffer);
      },
      close: () => {
        sending = false;
        stopCapture();
        stream.getTracks().forEach((track) => track.stop());
      },
    };
  } catch (error) {
    stream.getTracks().forEach((track) => track.stop()); // 마이크 표시등이 켜진 채 남지 않게
    throw error;
  }
}
