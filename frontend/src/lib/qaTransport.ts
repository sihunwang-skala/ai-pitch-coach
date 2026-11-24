// src/lib/qaTransport.ts — 질의응답 연습이 음성 서버와 이야기하는 통로
// 화면은 이 모양만 알고, 안쪽이 연습용(가짜)인지 진짜 WebSocket인지는 모름
import { createMockQaTransport } from '@/mocks/qaSession';
import type { QaCommand, QaServerEvent } from '@/types/qa';

export interface QaTransport {
  onEvent: (listener: (event: QaServerEvent) => void) => void; // 서버가 보낸 것을 받을 곳을 정함
  send: (command: QaCommand) => void;
  close: () => void; // 연결을 끊고 남은 타이머를 정리함
}

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 연습용 서버를 씀 (api/videos.ts와 같은 규칙)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// 질의응답 연습을 할 수 있는지. 진짜 연결이 아직 없어서, 연습용 데이터 모드가 아니면 화면이 '준비 중'을 보여 줌
export const IS_QA_AVAILABLE = USE_MOCK;

// TODO: 진짜 연결 만들기 (연결 방법이 정해진 뒤). 만들고 나면 IS_QA_AVAILABLE을 true로
//   - WebSocket ws(s)://<호스트>/ws/voice?… — 시작 값(case·turn·passage·엔진 옵션)을 누가 채우는지 미정
//   - 마이크: AudioWorklet으로 잡아 모노 PCM16 16kHz 덩어리로 보내기 (START가 성공한 뒤부터)
//   - AI 목소리: 받은 PCM16 조각을 끊기지 않게 이어 틀기 (샘플레이트 확인 필요)
export function createQaTransport(): QaTransport {
  return createMockQaTransport();
}
