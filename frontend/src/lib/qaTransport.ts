// src/lib/qaTransport.ts — 질의응답 연습이 음성 서버와 이야기하는 통로
// 화면은 이 모양만 알고, 안쪽이 연습용(가짜)인지 진짜 WebSocket인지는 모름
import { createMockQaTransport } from '@/mocks/qaSession';
import type { QaCommand, QaServerEvent } from '@/types/qa';
import { prepareQaAudio, releaseQaAudio } from './qaAudio';
import { createVoiceQaTransport } from './qaVoiceTransport';

export interface QaTransport {
  onEvent: (listener: (event: QaServerEvent) => void) => void; // 서버가 보낸 것을 받을 곳을 정함
  // 연결하다 실패했을 때(접속권·마이크·서버 연결) 문장을 받을 곳을 정함. 연습 도중의 오류는 ERROR 신호로 옴
  onConnectError: (listener: (message: string) => void) => void;
  send: (command: QaCommand) => void; // 연결이 끝나기 전에 START를 보내면 연결된 뒤에 나감
  close: () => void; // 연결을 끊고 마이크·소리·남은 타이머를 정리함
}

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 연습용 서버를 씀 (api/videos.ts와 같은 규칙)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// proposalId: 접속권과 '내가 추가한 질문'을 받을 제안
export function createQaTransport(proposalId: number): QaTransport {
  return USE_MOCK ? createMockQaTransport() : createVoiceQaTransport(proposalId);
}

// '연습 시작하기'를 누른 순간에 부름 — 브라우저가 누른 순간에만 소리를 켜 주기도 해서 미리 켜 둠 (연습용 서버는 소리가 없음)
export function prepareQaSound() {
  if (!USE_MOCK) void prepareQaAudio();
}

// 연결하기 전에 그만둘 때(3초를 세다가 화면을 떠남) 켜 둔 소리 장치를 닫음
export function releaseQaSound() {
  if (!USE_MOCK) releaseQaAudio();
}
