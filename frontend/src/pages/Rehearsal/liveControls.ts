// pages/Rehearsal/liveControls.ts — 실시간 발표 아래 버튼 줄 규칙
// 녹화 상태마다 어떤 버튼을 보일지(getLiveControls), 화면을 떠나면 녹화가 사라지는지(isTakeAtRisk)
import type { RecorderState } from './useRecorder';

export interface LiveControlInput {
  recorderState: RecorderState;
  isCounting: boolean; // '발표 시작하기'를 누르고 5초를 세는 중
  isFinishing: boolean; // 녹화를 멈추고 마지막 받아쓰기 조각을 보내는 중
  hasTake: boolean; // 끝낸 녹화본을 들고 있음 (아직 분석을 시작하지 못함)
  isSending: boolean; // 녹화본을 올리거나 분석을 다시 시작하는 중
  finishFailed: boolean; // 녹화를 마무리하지 못함 (녹화본이 없음)
  uploadFailed: boolean; // 녹화본을 올리지 못함 (녹화본은 그대로 있음)
  canRestart: boolean; // 영상은 올렸고 분석 시작만 다시 하면 됨
}

// start: 발표 시작하기 / counting: 취소 · 바로 시작
// recording: 일시정지(이어서 하기) · 발표 끝내기 · 다시 찍기
// review: 끝낸 뒤 확인 — 이대로 올리기 · 다시 찍기 (올리는 중에도 이 줄에서 진행률을 보여 줌)
// retry: 녹화본 다시 올리기 · 다시 찍기 / restart: 분석 다시 시작
// failed: 다시 찍기만 / done: 다 올려서 분석을 시작함 — 다시 찍기만
export type LiveControls =
  'start' | 'counting' | 'recording' | 'review' | 'retry' | 'restart' | 'failed' | 'done';

export function getLiveControls(input: LiveControlInput): LiveControls {
  switch (input.recorderState) {
    case 'idle':
      return input.isCounting ? 'counting' : 'start';
    case 'recording':
    case 'paused':
      return 'recording';
    case 'stopped':
      if (input.finishFailed) return 'failed';
      if (input.canRestart) return 'restart';
      if (input.uploadFailed && !input.isSending) return 'retry';
      if (input.isFinishing || input.isSending || input.hasTake) return 'review';
      return 'done';
  }
}

// 지금 화면을 떠나면 녹화가 사라지는지 — 그렇다면 다른 화면으로 가기 전에 한 번 물음
// 올리는 중에는 묻지 않음 (이미 보내고 있어서 '버리고 나갈까요?'가 맞지 않음)
export function isTakeAtRisk(input: LiveControlInput): boolean {
  if (input.recorderState === 'recording' || input.recorderState === 'paused') return true;
  if (input.recorderState !== 'stopped' || input.isSending) return false;
  return input.isFinishing || input.hasTake;
}

// '다시 찍기'를 누르면 한 번 물을지 — 버릴 녹화(녹화 중이거나 끝낸 녹화본)가 있을 때만
// 마무리 실패(failed)·다 올린 뒤(done)에는 버릴 것이 없어서 바로 새로 찍음
export function shouldConfirmRetake(controls: LiveControls): boolean {
  return controls === 'recording' || controls === 'review' || controls === 'retry';
}
