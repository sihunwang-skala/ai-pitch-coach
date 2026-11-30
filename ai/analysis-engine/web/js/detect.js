// 엔진 화면용 감지 입구. 감지 자체(MotionDetector + Worker)는 앱과 같이 쓰는 vision/에 있고, 여기엔 모델 비교(benchmark)만 남았다.
// 기존 화면(rehearse.js·check_separate.html·models.html)이 이 파일을 import하므로 MotionDetector를 다시 내보낸다.
// 모델·라이브러리는 web/vendor/mediapipe의 로컬 파일 (tools/fetch_mediapipe.sh) — CDN을 쓰지 않는다.
import {
  FilesetResolver, FaceLandmarker, PoseLandmarker, HandLandmarker, GestureRecognizer,
} from "../vendor/mediapipe/vision_bundle.mjs";

const BASE = new URL("../vendor/mediapipe/", import.meta.url).href;
export const MODELS = {
  face: "face_landmarker.task", pose_lite: "pose_landmarker_lite.task", pose_full: "pose_landmarker_full.task",
  pose_heavy: "pose_landmarker_heavy.task", hand: "hand_landmarker.task", gesture: "gesture_recognizer.task",
};

// 감지 Worker를 부르는 MotionDetector는 앱과 같이 쓰려고 vision/detect.js로 옮겼다(고도화 22번). 예전 import가 그대로 되게 다시 내보낸다.
export { MotionDetector } from "./vision/detect.js";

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
