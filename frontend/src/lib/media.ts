// src/lib/media.ts — 카메라·마이크를 켤 때 쓰는 설정. 장치 확인과 실시간 발표(녹화)가 반드시 같은 값을 써야 함
// 엔진 리허설 코드(ai/analysis-engine/web/js/rehearse.js)와 같은 값 — 바꿀 땐 엔진 쪽과 같이
// 브라우저 감지 결과(timeline)가 아직 없을 때 보내는 빈 값
// TODO: 실시간 발표는 얼굴·자세 감지 결과를 넣어야 시선·몸 지표가 나옴 (은주 님과 모양 확인)
export function createEmptyTimeline(): Blob {
  return new Blob(['{}'], { type: 'application/json' });
}

export const REHEARSAL_MEDIA_CONSTRAINTS: MediaStreamConstraints = {
  video: { width: 1280, height: 720 },
  // 브라우저 기본값은 자동 음량 조절·잡음 제거가 켜져 있어서, 그대로 녹화하면 목소리 크기(dB) 지표가 틀려짐
  audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
};
