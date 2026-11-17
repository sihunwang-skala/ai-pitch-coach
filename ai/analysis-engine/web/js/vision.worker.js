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
let face, faceCrop, pose, hand, lastTs = 0;

// ── 얼굴을 화면 전체에서 못 찾을 때 상반신 코 위치 주변을 잘라 다시 찾기 (구현기록 67, 결정기록 26 "다른 감지로 보완")
// 왜: 얼굴 감지기(BlazeFace)는 화면을 128×128로 줄여 본다. 사람이 멀리 앉으면(영상 2·7) 얼굴이 10픽셀 남짓이라
//     화면 전체로는 처음부터 못 찾고, 우연히 한 번 찾은 뒤부터만 추적으로 따라갔다(영상 2 처음 0~103초, 영상 7 2~31초 "얼굴 안 보임").
//     같은 장면을 코 주변(어깨너비 1.2배 반경)으로 자르면 10장 모두 찾음(Python MediaPipe로 확인, 구현기록 67).
// 방법: 자른 장면은 별도 IMAGE 모드 모델(faceCrop)로 찾는다 — VIDEO 모드 모델에 잘린 장면을 섞으면 추적이 엉킨다.
//       점 좌표는 원래 화면 좌표로 되돌린다. 얼굴 방향(yaw·pitch)은 자른 장면 기준이라 좌우가 화면 전체로 찾은 값보다
//       4~10° 작게 나온다(사람이 화면 가운데에서 멀수록 큼). 시선 허용 범위(좌우 20°) 안이라 서버는 같은 기준을 쓴다 —
//       기준을 따로 잡아 봤지만 정답 초안 대비 나아지지 않았다(영상 2 97.7→97.7%, 영상 7 96.2→95.8%, 구현기록 67).
//       어느 쪽으로 찾았는지 나중에 가려 볼 수 있게 faceSrc: "crop"을 단다.
const CROP_HALF_SW = 1.2; // 자르는 반경 = 어깨너비 × 1.2 (Python 시험값, 근거는 구현기록 67)
const CROP_MIN_PX = 256;  // 자른 장면이 이보다 작으면 키워서 넣는다(설계값)
let cropCanvas = null;

function cropBox(hint, W, H) {
  // hint: 같은 시각 상반신 감지 결과 {nose, ls, rs, pose}. 어깨가 둘 다 보일 때만 쓴다
  if (!hint?.pose || !hint.nose || !hint.ls || !hint.rs) return null;
  const sw = Math.abs(hint.ls[0] - hint.rs[0]) * W;
  if (sw < 8) return null;
  const half = Math.round(CROP_HALF_SW * sw);
  const cx = Math.round(hint.nose[0] * W), cy = Math.round(hint.nose[1] * H);
  const x0 = Math.max(0, cx - half), y0 = Math.max(0, cy - half);
  const x1 = Math.min(W, cx + half), y1 = Math.min(H, cy + half);
  return x1 - x0 > 16 && y1 - y0 > 16 ? { x0, y0, w: x1 - x0, h: y1 - y0 } : null;
}

function detectFaceInCrop(bitmap, box) {
  const s = Math.max(1, CROP_MIN_PX / Math.max(box.w, box.h));
  const cw = Math.round(box.w * s), ch = Math.round(box.h * s);
  if (!cropCanvas) cropCanvas = new OffscreenCanvas(cw, ch);
  cropCanvas.width = cw; cropCanvas.height = ch;
  cropCanvas.getContext("2d").drawImage(bitmap, box.x0, box.y0, box.w, box.h, 0, 0, cw, ch);
  const shot = cropCanvas.transferToImageBitmap(); // ImageBitmap으로 넘긴다(모든 버전이 받는 형식)
  let r;
  try { r = faceCrop.detect(shot); } finally { shot.close(); }
  if (!r?.faceLandmarks?.length) return null;
  // 점 좌표를 원래 화면 비율 좌표로 되돌린다 (자른 장면 0~1 → 화면 0~1)
  const W = bitmap.width, H = bitmap.height;
  r.faceLandmarks = r.faceLandmarks.map((pts) => pts.map((p) => ({ ...p, x: (box.x0 + p.x * box.w) / W, y: (box.y0 + p.y * box.h) / H })));
  return r;
}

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

function detect(bitmap, t, hint) {
  const ts = Math.max(Math.round(t * 1000) + 1, lastTs + 1);
  lastTs = ts;
  const aspect = bitmap.width / bitmap.height;
  // 올린 모델의 칸만 채운다. 모델을 따로 돌리면(only) 결과를 같은 t로 합친다 (실행순서와_부하.pdf, 구현기록 43)
  const f = { t: Math.round(t * 100) / 100 };
  const lm = { face: null, pose: null, hands: [] };

  // 상반신을 먼저 본다 — 얼굴을 못 찾았을 때 코 위치로 잘라 다시 찾으려고(구현기록 67). 모델끼리는 서로 영향이 없어 순서만 바뀜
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

  let fr = face ? face.detectForVideo(bitmap, ts) : null;
  if (face) f.face = false;
  // 화면 전체에서 못 찾았으면 코 주변을 잘라 다시(위 설명). 코 위치는 같은 Worker의 상반신 결과(한꺼번에 돌릴 때)나
  // 앞서 돌린 자세 훑기 결과(업로드 영상, rehearse.js가 hint로 넘김)
  let crop = false;
  if (face && !fr?.faceLandmarks?.length && faceCrop) {
    const box = cropBox(hint || (f.pose ? f : null), bitmap.width, bitmap.height);
    if (box) { fr = detectFaceInCrop(bitmap, box); crop = !!fr; }
  }
  if (fr?.faceLandmarks?.length) {
    const cats = fr.faceBlendshapes?.[0]?.categories || [];
    const g = (n) => cats.find((c) => c.categoryName === n)?.score ?? 0;
    const [yaw, pitch] = gazeAngles(fr.facialTransformationMatrixes?.[0], g);
    Object.assign(f, {
      face: true, ...(crop ? { faceSrc: "crop" } : {}), yaw: Math.round(yaw * 10) / 10, pitch: Math.round(pitch * 10) / 10,
      smile: r3((g("mouthSmileLeft") + g("mouthSmileRight")) / 2),
      fc: Object.fromEntries(FACE_COEFFICIENTS.map(([k]) => [k, r3(g(k))])),
    });
    lm.face = fr.faceLandmarks[0].filter((_, i) => i % 6 === 0).map((p) => [p.x, p.y]);
  }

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
        // 자른 장면용(IMAGE 모드, 위 설명). 실패해도 감지는 예전처럼 돈다
        try {
          [faceCrop] = await make(FaceLandmarker, "face_landmarker.task", { numFaces: 1, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true, runningMode: "IMAGE" });
          used.push("Face crop");
        } catch { faceCrop = null; }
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
        const out = detect(data.bitmap, data.t, data.hint);
        self.postMessage({ type: "result", ...out, ms: Math.round(performance.now() - started) });
      } finally { data.bitmap.close(); }
    }
  } catch (e) {
    self.postMessage({ type: "error", message: e.message || String(e) });
  }
};
