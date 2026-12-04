// src/lib/media.ts — 카메라·마이크를 켤 때 쓰는 설정. 장치 확인과 실시간 발표(녹화)가 반드시 같은 값을 써야 함
// React 리허설 녹화 설정.
import type { LiveCaptionSummary } from '@/lib/liveCaption/liveCaptionSender';
import { VISION_FPS, type TimelineFrame } from '@/lib/visionDetect';

// 분석 요청에 넣는 timeline. 칸 이름은 엔진 화면(rehearse.js upload)과 같음
//  - frames: 0.1초마다 감지한 얼굴·자세·손 (lib/visionDetect) → 시선·몸 흔들림·손짓·얼굴 만지기 지표
//    슬라이드 쪽으로 몸 돌림(SLIDE_STARE·SLIDE_REF)도 여기 몸 방향(tw)으로 나옴 (#191 은주 님)
//    감지한 장면이 없으면(null이거나 빔) fps·frames를 빼고 보냄 → 분석은 되고 그 지표만 빠짐
//  - live_caption: 실시간 발표의 받아쓰기 세션 → 엔진이 녹화 중 받아 적은 단어를 분석에 다시 씀
//  - slide_video: 엔진이 영상 속 PPT 화면을 읽어 장 넘김을 찾게 함
//    올린 영상에만 넣음 (감지를 건너뛰어도) — 카메라 녹화에는 PPT가 안 찍혀서 읽는 시간만 들고,
//    잘못 찾으면 스크립트로 어림한 장 넘김을 덮을 수 있음 (#191 승민 님 1, 엔진 화면도 영상 파일에만 있는 옵션)
// 넣을 칸이 하나도 없으면 빈 timeline
export function createTimeline(
  frames: TimelineFrame[] | null,
  liveCaption: LiveCaptionSummary | null = null,
  { slideVideo = false }: { slideVideo?: boolean } = {},
): Blob {
  const timeline = {
    ...(frames !== null && frames.length > 0 ? { fps: VISION_FPS, frames } : {}),
    ...(liveCaption !== null ? { live_caption: liveCaption } : {}),
    ...(slideVideo ? { slide_video: true } : {}),
  };
  return new Blob([JSON.stringify(timeline)], { type: 'application/json' });
}

// 영상 파일의 길이(초)를 읽음. 못 읽으면 null (진행 막대의 기준 시간에만 쓰므로 실패해도 올리기는 계속함)
export function readVideoDurationSec(file: Blob): Promise<number | null> {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const video = document.createElement('video');
    const finish = (value: number | null) => {
      URL.revokeObjectURL(url);
      resolve(value);
    };
    video.preload = 'metadata';
    video.onloadedmetadata = () => finish(Number.isFinite(video.duration) ? video.duration : null);
    video.onerror = () => finish(null);
    video.src = url;
  });
}

export const REHEARSAL_MEDIA_CONSTRAINTS: MediaStreamConstraints = {
  video: { width: 1280, height: 720 },
  // 브라우저 기본값은 자동 음량 조절·잡음 제거가 켜져 있어서, 그대로 녹화하면 목소리 크기(dB) 지표가 틀려짐
  audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
};

// 장치 확인에서 고른 마이크(에어팟 등)로 켬. 고르지 않았으면 브라우저 기본 마이크 (12/4 QA 18번)
export function rehearsalMediaConstraints(micDeviceId?: string): MediaStreamConstraints {
  if (micDeviceId === undefined || micDeviceId === '') return REHEARSAL_MEDIA_CONSTRAINTS;
  const audio = REHEARSAL_MEDIA_CONSTRAINTS.audio as MediaTrackConstraints;
  return { ...REHEARSAL_MEDIA_CONSTRAINTS, audio: { ...audio, deviceId: { exact: micDeviceId } } };
}

// 리허설에서 고른 마이크를 기억해 두는 곳 (장치 확인 → 실시간 발표 화면, 다음 회차에도 같은 마이크)
// 질의응답 마이크(qa.micDeviceId)와 따로 둠. 저장소를 못 쓰면 기억하지 않음
const REHEARSAL_MIC_KEY = 'rehearsal.micDeviceId';

export function loadRehearsalMic(): string {
  try {
    return window.localStorage.getItem(REHEARSAL_MIC_KEY) ?? '';
  } catch {
    return '';
  }
}

export function saveRehearsalMic(deviceId: string): void {
  try {
    if (deviceId === '') window.localStorage.removeItem(REHEARSAL_MIC_KEY);
    else window.localStorage.setItem(REHEARSAL_MIC_KEY, deviceId);
  } catch {
    // 기억하지 못해도 이 화면에서는 고른 마이크를 씀
  }
}
