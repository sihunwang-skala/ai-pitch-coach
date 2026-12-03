// src/lib/qaTransport.ts — 질의응답 연습이 음성 서버와 이야기하는 통로
// 화면은 이 모양만 알고, 안쪽이 연습용(가짜)인지 진짜 WebSocket인지는 모름
import { createMockQaTransport } from '@/mocks/qaSession';
import type { QaCommand, QaServerEvent } from '@/types/qa';
import type { SpeechPose } from './audio/pcmPlayer';
import { createBrowserVoiceDeps, createVoiceTransport } from './qaVoiceTransport';

export interface QaTransport {
  readSpeechPose?: () => SpeechPose;
  onEvent: (listener: (event: QaServerEvent) => void) => void; // 서버가 보낸 것을 받을 곳을 정함
  send: (command: QaCommand) => void;
  close: () => void; // 연결을 끊고 남은 타이머·마이크·소리를 정리함
}

// proposalId: 접속권과 '내가 추가한 질문'을 받을 제안 (내 질문은 연결할 때 새로 받아 START에 같이 보냄)
// warmup: 첫 연습이면 true → START에 warmup: true를 같이 보내 본 질문 전에 연습 질문을 받음 (#201)
// micDeviceId: 마이크 확인 창에서 고른 마이크 ('' 또는 없으면 브라우저 기본 마이크)
export interface QaTransportOptions {
  proposalId: number;
  warmup?: boolean;
  micDeviceId?: string;
}

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 연습용 서버를 씀 (api/videos.ts와 같은 규칙)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';
// 진짜 음성 서버에 붙을지. 접속권 API(백엔드)와 /qa 경로(배포)가 준비되면 빌드할 때 VITE_QA_VOICE=true
const USE_VOICE = import.meta.env.VITE_QA_VOICE === 'true';

// 질의응답 연습을 할 수 있는지. 아니면 화면이 '준비 중'을 보여 줌
export const IS_QA_AVAILABLE = USE_MOCK || USE_VOICE;

// 연습 시작하기를 누를 때 부름 (버튼을 누른 때 만들어야 AI 목소리를 틀 수 있음). 만들자마자 연결을 시작함
export function createQaTransport(options: QaTransportOptions): QaTransport {
  if (USE_MOCK) return createMockQaTransport({ warmup: options.warmup });
  return createVoiceTransport(createBrowserVoiceDeps(options.proposalId, options.micDeviceId), {
    warmup: options.warmup,
    isSingleInterviewer: true,
  });
}
