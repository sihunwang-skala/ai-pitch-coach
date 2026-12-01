// src/lib/media.ts — 카메라·마이크를 켤 때 쓰는 설정. 장치 확인과 실시간 발표(녹화)가 반드시 같은 값을 써야 함
// 엔진 리허설 코드(ai/analysis-engine/web/js/rehearse.js)와 같은 값 — 바꿀 땐 엔진 쪽과 같이
import type { LiveCaptionSummary } from '@/lib/liveCaption/liveCaptionSender';

// 브라우저 감지 결과(timeline)가 아직 없을 때 보내는 빈 값
// TODO: 실시간 발표는 얼굴·자세 감지 결과를 넣어야 시선·몸 지표가 나옴 (은주 님과 모양 확인)
export function createEmptyTimeline(): Blob {
  return new Blob(['{}'], { type: 'application/json' });
}

// 실시간 발표의 timeline: 녹화 중 받아쓰기 세션(live_caption)을 넣음 → 엔진이 녹화 중 받아 적은 단어를 분석에 다시 씀
// 칸 이름은 엔진 화면(rehearse.js upload)과 같음. 받아쓰기를 못 했으면(null) 빈 timeline
export function createLiveTimeline(liveCaption: LiveCaptionSummary | null): Blob {
  if (liveCaption === null) return createEmptyTimeline();
  return new Blob([JSON.stringify({ live_caption: liveCaption })], { type: 'application/json' });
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
