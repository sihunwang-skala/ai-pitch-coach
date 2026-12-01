// src/lib/media.ts — 카메라·마이크를 켤 때 쓰는 설정. 장치 확인과 실시간 발표(녹화)가 반드시 같은 값을 써야 함
// 엔진 리허설 코드(ai/analysis-engine/web/js/rehearse.js)와 같은 값 — 바꿀 땐 엔진 쪽과 같이
import type { LiveCaptionSummary } from '@/lib/liveCaption/liveCaptionSender';
import { VISION_FPS, type TimelineFrame } from '@/lib/visionDetect';

// 브라우저 감지를 못 했을 때 보내는 빈 값 — 분석은 되지만 리포트에 시선·몸 지표가 빠짐
export function createEmptyTimeline(): Blob {
  return new Blob(['{}'], { type: 'application/json' });
}

// 분석 요청에 넣는 timeline. 칸 이름은 엔진 화면(rehearse.js upload)과 같음
//  - frames: 0.1초마다 감지한 얼굴·자세·손 (lib/visionDetect) → 시선·몸 흔들림·손짓·얼굴 만지기 지표
//  - slide_video: 영상 속 슬라이드 전환도 엔진이 읽게 함 (슬라이드 쪽으로 몸 돌림 SLIDE_STARE·SLIDE_REF)
//  - live_caption: 실시간 발표의 받아쓰기 세션 → 엔진이 녹화 중 받아 적은 단어를 분석에 다시 씀
// 감지한 장면이 없으면(frames가 null이거나 빔) 예전처럼 보냄: 받아쓰기만 있으면 그것만, 둘 다 없으면 빈 timeline
export function createTimeline(
  frames: TimelineFrame[] | null,
  liveCaption: LiveCaptionSummary | null = null,
): Blob {
  const caption = liveCaption === null ? {} : { live_caption: liveCaption };
  if (frames === null || frames.length === 0) {
    if (liveCaption === null) return createEmptyTimeline();
    return new Blob([JSON.stringify(caption)], { type: 'application/json' });
  }
  const timeline = { fps: VISION_FPS, frames, ...caption, slide_video: true };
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
