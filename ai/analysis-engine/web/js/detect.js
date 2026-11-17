// 모션 감지: MediaPipe Face Landmarker + Pose Landmarker + Gesture Recognizer를 Worker(vision.worker.js)에서 돌려
// 10Hz 프레임 하나를 analysis/motion.py·script.py가 읽는 형식으로 만든다.
// 모델·라이브러리는 web/vendor/mediapipe의 로컬 파일 (tools/fetch_mediapipe.sh) — CDN을 쓰지 않는다.
import {
  FilesetResolver, FaceLandmarker, PoseLandmarker, HandLandmarker, GestureRecognizer,
} from "../vendor/mediapipe/vision_bundle.mjs";

const BASE = new URL("../vendor/mediapipe/", import.meta.url).href;
export const MODELS = {
  face: "face_landmarker.task", pose_lite: "pose_landmarker_lite.task", pose_full: "pose_landmarker_full.task",
  pose_heavy: "pose_landmarker_heavy.task", hand: "hand_landmarker.task", gesture: "gesture_recognizer.task",
};

export class MotionDetector {
  // options.hands: 손 모양 인식(Gesture Recognizer)까지 돌릴지, options.only: 모델 하나만
  // only: 모델 하나만 올림("face" | "pose" | "hand"). 업로드 영상은 모델마다 따로 훑어 순간 부하를 줄인다 (구현기록 43)
  async init(onStatus = () => {}, { hands = true, pose = "lite", only = null } = {}) {
    onStatus("영상 모델 불러오는 중");
    this.worker = new Worker(new URL("./vision.worker.js", import.meta.url), { type: "module" });
    this.busy = false;
    const ready = await this.request({ type: "init", hands, pose, only });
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

async function create(kind, delegate = "GPU") {
  const fs = await FilesetResolver.forVisionTasks(BASE + "wasm");
  const base = { baseOptions: { modelAssetPath: BASE + "models/" + MODELS[kind], delegate }, runningMode: "VIDEO" };
  if (kind === "face")
    return FaceLandmarker.createFromOptions(fs, { ...base, numFaces: 1, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true });
  if (kind === "hand") return HandLandmarker.createFromOptions(fs, { ...base, numHands: 2 });
  if (kind === "gesture") return GestureRecognizer.createFromOptions(fs, { ...base, numHands: 2 });
  return PoseLandmarker.createFromOptions(fs, { ...base, numPoses: 1 });
}

// 모델 비교용: 후보 모델을 같은 영상으로 n번씩 돌려 1회 평균 처리 시간(ms)을 잰다.
export async function benchmark(video, kinds, n = 40, onStatus = () => {}) {
  const out = [];
  for (const kind of kinds) {
    for (const delegate of ["GPU", "CPU"]) {
      onStatus(`${kind} (${delegate}) 측정 중`);
      let det;
      try { det = await create(kind, delegate); } catch (e) { out.push({ kind, delegate, error: String(e) }); continue; }
      const run = (ts) => (kind === "gesture" ? det.recognizeForVideo(video, ts) : det.detectForVideo(video, ts));
      let ts = performance.now();
      for (let i = 0; i < 5; i++) run((ts += 34)); // 예열
      let found = 0;
      const t0 = performance.now();
      for (let i = 0; i < n; i++) {
        const r = run((ts += 34));
        if ((r.faceLandmarks || r.landmarks)?.length) found++;
      }
      const ms = (performance.now() - t0) / n;
      out.push({ kind, delegate, ms: Math.round(ms * 10) / 10, found: found / n });
      det.close();
    }
  }
  return out;
}
