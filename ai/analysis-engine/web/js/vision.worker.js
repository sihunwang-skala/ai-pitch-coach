// 영상 모델을 화면(메인 스레드)과 따로 돌리는 Worker. 화면이 끊기지 않게 한다.
// 방식 출처: gesture-script-demo(Cue)의 pose.worker.js·details.worker.js (프레임 한 장씩 ImageBitmap으로 받음)
import {
  FilesetResolver, FaceLandmarker, PoseLandmarker, GestureRecognizer,
} from "../vendor/mediapipe/vision_bundle.mjs";
import { classifyPose, interpretHands, FACE_COEFFICIENTS } from "./gestures.js";

// MediaPipe는 Worker에서 wasm 로더를 importScripts로 읽는데, 모듈 Worker에서는 그 함수가 오류를 낸다.
// Worker에서는 동기 XHR이 허용되므로 같은 동작(받아서 전역에서 실행)을 대신 해 준다.
self.importScripts = (...urls) => {
  for (const url of urls) {
    const x = new XMLHttpRequest();
    x.open("GET", url, false);
    x.send();
    (0, eval)(x.responseText);
  }
};

const BASE = new URL("../vendor/mediapipe/", import.meta.url).href;
let face, pose, hand, lastTs = 0;

async function create(Task, model, options, delegate) {
  const files = await FilesetResolver.forVisionTasks(BASE + "wasm");
  return Task.createFromOptions(files, {
    baseOptions: { modelAssetPath: BASE + "models/" + model, delegate },
    canvas: new OffscreenCanvas(1, 1), runningMode: "VIDEO", ...options,
  });
}
// GPU가 안 되는 기기에서는 CPU로 다시 만든다
async function make(Task, model, options) {
  try { return [await create(Task, model, options, "GPU"), "GPU"]; }
  catch { return [await create(Task, model, options, "CPU"), "CPU"]; }
}

const deg = (r) => (r * 180) / Math.PI;
const r3 = (v) => Math.round(v * 1000) / 1000;

// 머리 방향(변환 행렬) + 눈동자 방향(블렌드셰이프)을 더해 '시선 각도'로 쓴다.
function gazeAngles(matrix, g) {
  let yaw = 0, pitch = 0;
  if (matrix) {
    const d = matrix.data; // 4x4 열 우선. 얼굴 정면 방향 = 3번째 열
    let fx = d[8], fy = d[9], fz = d[10];
    if (fz < 0) { fx = -fx; fy = -fy; fz = -fz; }
    yaw = deg(Math.atan2(fx, fz));
    pitch = deg(Math.atan2(fy, Math.hypot(fx, fz)));
  }
  yaw += 30 * (g("eyeLookOutLeft") + g("eyeLookInRight") - g("eyeLookInLeft") - g("eyeLookOutRight")) / 2;
  pitch += 30 * (g("eyeLookDownLeft") + g("eyeLookDownRight") - g("eyeLookUpLeft") - g("eyeLookUpRight")) / 2;
  return [yaw, pitch];
}

function detect(bitmap, t) {
  const ts = Math.max(Math.round(t * 1000) + 1, lastTs + 1);
  lastTs = ts;
  const aspect = bitmap.width / bitmap.height;
  // 올린 모델의 칸만 채운다. 모델을 따로 돌리면(only) 결과를 같은 t로 합친다 (실행순서와_부하.pdf, 구현기록 43)
  const f = { t: Math.round(t * 100) / 100 };
  const lm = { face: null, pose: null, hands: [] };

  const fr = face ? face.detectForVideo(bitmap, ts) : null;
  if (face) f.face = false;
  if (fr?.faceLandmarks?.length) {
    const cats = fr.faceBlendshapes?.[0]?.categories || [];
    const g = (n) => cats.find((c) => c.categoryName === n)?.score ?? 0;
    const [yaw, pitch] = gazeAngles(fr.facialTransformationMatrixes?.[0], g);
    Object.assign(f, {
      face: true, yaw: Math.round(yaw * 10) / 10, pitch: Math.round(pitch * 10) / 10,
      smile: r3((g("mouthSmileLeft") + g("mouthSmileRight")) / 2),
      fc: Object.fromEntries(FACE_COEFFICIENTS.map(([k]) => [k, r3(g(k))])),
    });
    lm.face = fr.faceLandmarks[0].filter((_, i) => i % 6 === 0).map((p) => [p.x, p.y]);
  }

  const pr = pose ? pose.detectForVideo(bitmap, ts) : null;
  if (pose) f.pose = false;
  const pl = pr?.landmarks?.[0];
  if (pl) {
    const p = (i) => [Math.round(pl[i].x * 1e4) / 1e4, Math.round(pl[i].y * 1e4) / 1e4];
    // 화면 밖 좌표는 보이지 않는 것으로 친다
    const vis = (i) => (pl[i].x < 0 || pl[i].x > 1 || pl[i].y < 0 || pl[i].y > 1 ? 0 : pl[i].visibility ?? 0);
    const c = classifyPose(pl, aspect);
    Object.assign(f, {
      pose: vis(11) > 0.5 && vis(12) > 0.5,
      nose: p(0), ls: p(11), rs: p(12), lw: p(15), rw: p(16),
      lwVis: Math.round(vis(15) * 100) / 100, rwVis: Math.round(vis(16) * 100) / 100,
      g: c.kind, gObs: c.observable, gQ: Math.round(c.quality * 100) / 100,
    });
    lm.pose = pl.map((q) => [q.x, q.y, q.visibility ?? 0]);
  } else if (pose) Object.assign(f, { g: null, gObs: false, gQ: 0 });

  if (hand) {
    const h = hand.recognizeForVideo(bitmap, ts);
    const hands = (h.landmarks || []).map((landmarks, i) => ({
      landmarks, category: h.gestures[i]?.[0]?.categoryName || "None", score: h.gestures[i]?.[0]?.score || 0,
    }));
    const hi = interpretHands(hands);
    Object.assign(f, { hk: hi.kinds, hObs: hi.observable, hs: Object.fromEntries(Object.entries(hi.scores).map(([k, v]) => [k, r3(v)])) });
    lm.hands = hands.map((x) => x.landmarks.map((q) => [q.x, q.y]));
  }
  return { frame: f, landmarks: lm };
}

self.onmessage = async ({ data }) => {
  try {
    if (data.type === "init") {
      // only: 이 Worker가 올릴 모델 하나("face" | "pose" | "hand"). 없으면 예전처럼 모두(카메라 연습은 한꺼번에)
      const want = (k) => !data.only || data.only === k;
      const used = [];
      let d;
      if (want("face")) {
        [face, d] = await make(FaceLandmarker, "face_landmarker.task", { numFaces: 1, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true });
        used.push(`Face ${d}`);
      }
      if (want("pose")) {
        [pose, d] = await make(PoseLandmarker, `pose_landmarker_${data.pose || "lite"}.task`, { numPoses: 1 });
        used.push(`Pose ${data.pose || "lite"} ${d}`);
      }
      if (data.hands && want("hand")) {
        [hand, d] = await make(GestureRecognizer, "gesture_recognizer.task", { numHands: 2 });
        used.push(`Gesture ${d}`);
      }
      self.postMessage({ type: "ready", models: used });
    } else if (data.type === "frame") {
      const started = performance.now();
      try {
        const out = detect(data.bitmap, data.t);
        self.postMessage({ type: "result", ...out, ms: Math.round(performance.now() - started) });
      } finally { data.bitmap.close(); }
    }
  } catch (e) {
    self.postMessage({ type: "error", message: e.message || String(e) });
  }
};
