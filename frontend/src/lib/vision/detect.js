// 자동 복사본 — 원본: ai/analysis-engine/web/js/vision/detect.js
// 직접 고치지 말 것. 원본을 고친 뒤 ai/analysis-engine/tools/sync_vision_to_frontend.sh를 돌린다.
// 모션 감지: MediaPipe Face Landmarker + Pose Landmarker + Gesture Recognizer를 Worker(vision.worker.js)에서 돌려
// 10Hz 프레임 하나를 analysis/motion.py·script.py가 읽는 형식으로 만든다. 프레임 칸은 docs/React_감지_연결안_1129.md 3절.
// 위치: web/js/vision/ — 팀 React 앱과 같이 쓰는 감지 모듈(고도화 22번). tools/sync_vision_to_frontend.sh가 앱으로 복사한다.
// 이 파일은 MediaPipe를 직접 import하지 않는다(모델은 Worker 안에서만 올림). 모델 비교(benchmark)는 엔진 화면 전용이라 web/js/detect.js에 남겼다.

export class MotionDetector {
  // options.hands: 손 모양 인식(Gesture Recognizer)까지 돌릴지, options.only: 모델 하나만
  // only: 모델 하나만 올림("face" | "pose" | "hand"). 업로드 영상은 모델마다 따로 훑어 순간 부하를 줄인다 (구현기록 43)
  // base: 모델·wasm 주소(없으면 엔진 web/vendor/mediapipe/). 앱은 "/mediapipe/"처럼 자기 주소를 넘긴다
  async init(onStatus = () => {}, { hands = true, pose = "lite", only = null, base = null } = {}) {
    onStatus("영상 모델 불러오는 중");
    this.worker = new Worker(new URL("./vision.worker.js", import.meta.url), { type: "module" });
    this.busy = false;
    const ready = await this.request({ type: "init", hands, pose, only, base });
    this.models = ready.models;
    this.ms = 0;
    onStatus("준비됨");
  }

  request(data, transfer = []) {
    return new Promise((resolve, reject) => {
      this.worker.onmessage = ({ data }) => (data.type === "error" ? reject(Error(data.message)) : resolve(data));
      this.worker.onerror = (e) => reject(Error(e.message || "영상 모델 오류"));
      this.worker.postMessage(data, transfer);
    });
  }

  // video의 현재 장면을 보내 프레임 하나를 받는다. t는 녹화 시작 기준 초.
  // 앞 프레임을 아직 처리 중이면 null (Worker에 프레임이 쌓이지 않게 한 장만 둔다)
  // hint: 같은 시각 상반신 결과 {pose, nose, ls, rs} — 얼굴을 화면 전체에서 못 찾으면 코 주변을 잘라 다시 찾는 데 씀(구현기록 67)
  // research: 연구 모드면 원자료(raw)도 받는다(구현기록 75) → 돌려주는 장면의 _raw
  async detect(video, t, hint = null, research = false) {
    if (this.busy || !video.videoWidth) return null;
    this.busy = true;
    try {
      const ratio = Math.min(1, 960 / Math.max(video.videoWidth, video.videoHeight));
      const bitmap = await createImageBitmap(video, {
        resizeWidth: Math.round(video.videoWidth * ratio), resizeHeight: Math.round(video.videoHeight * ratio),
      });
      const r = await this.request({ type: "frame", bitmap, t, hint, research }, [bitmap]);
      this.ms = r.ms;
      return { ...r.frame, _landmarks: r.landmarks, ...(r.raw ? { _raw: r.raw } : {}) };
    } finally { this.busy = false; }
  }

  close() { this.worker?.terminate(); }
}
