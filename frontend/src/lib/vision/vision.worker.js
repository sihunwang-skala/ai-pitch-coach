// 자동 복사본 — 원본: ai/analysis-engine/web/js/vision/vision.worker.js
// 직접 고치지 말 것. 원본을 고친 뒤 ai/analysis-engine/tools/sync_vision_to_frontend.sh를 돌린다.
// 영상 모델을 화면(메인 스레드)과 따로 돌리는 Worker. 화면이 끊기지 않게 한다.
// 방식 출처: gesture-script-demo(Cue)의 pose.worker.js·details.worker.js (프레임 한 장씩 ImageBitmap으로 받음)
// 위치: web/js/vision/ — 팀 React 앱도 같은 감지를 쓰게 감지에 필요한 것만 이 폴더에 모았다(고도화 22번, React_감지_연결안_1129).
//   tools/sync_vision_to_frontend.sh가 frontend/src/lib/vision/으로 복사한다. 그때 아래 "@sync:mediapipe" 줄의 import 경로만
//   npm 패키지 "@mediapipe/tasks-vision"(같은 0.10.14)으로 바뀐다 — 엔진은 tools/fetch_mediapipe.sh로 받은 파일, 앱은 npm 패키지.
import {
  FilesetResolver, FaceLandmarker, PoseLandmarker, GestureRecognizer,
} from "@mediapipe/tasks-vision"; // @sync:mediapipe
import { classifyPose, interpretHands, FACE_COEFFICIENTS } from "./gesture-core.js";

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

// 모델(.task)·wasm을 받을 주소. 엔진 화면은 기본값(web/vendor/mediapipe/), 앱은 init 때 base로 자기 주소를 넘긴다
// (앱은 프론트 이미지의 public/mediapipe/에 둠). 끝은 "/"로 맞춘다.
let BASE = new URL("../../vendor/mediapipe/", import.meta.url).href;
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

// ── 연구 모드(원자료 저장, 구현기록 75): 켜면 장면마다 아래를 raw로 더 돌려준다. 끄면(기본) 예전과 똑같다
//   몸 33점: 화면 좌표(x, y, z, 보임) + 3D 좌표(worldLandmarks, 엉덩이 중심 기준 미터) — 3D 정규화·손짓 종류 분류용
//   손 최대 2개 × 21점: 화면 좌표 + 3D 좌표 + 왼손/오른손 — 손짓 종류·손가락 버릇용
//   얼굴: 표정 계수 52개 전부(지금은 6개만 저장) + 머리 방향 행렬 16개 — 말한 사람 확인(입 벌어짐)·인상용
//   얼굴 점 478개는 넣지 않는다(얼굴 모양 그대로라 개인정보가 크고, 장면당 약 1,400개 숫자로 크기도 큼)
//   숫자는 소수 4자리. 15분(9,000장면)이면 JSON 약 30MB, 압축하면 몇 MB(rehearse.js가 gzip으로 올림)
const r4 = (v) => Math.round(v * 1e4) / 1e4;
const pts = (arr, z = true, vis = false) => (arr || []).map((q) => [r4(q.x), r4(q.y), ...(z ? [r4(q.z ?? 0)] : []), ...(vis ? [r4(q.visibility ?? 0)] : [])]);

// ── 발표자 고정(구현기록 77, 결정기록 26 ③ 같은 사람 추적): 몸 최대 MAX_PEOPLE명·얼굴 3개·손 4개를 찾은 뒤 발표자 것만 고른다.
// 왜: 예전엔 몸 1명·얼굴 1개만 찾아(numPoses·numFaces 1) 다른 사람이 화면에 들어오면 MediaPipe가 그 사람을 골라
//     발표자 대신 그 사람의 시선·손짓을 잴 수 있었다(촬영시험 계획 H1~H7 "다른 사람" 조건)
// 고르는 법: 직전에 고른 발표자의 어깨 중심에서 가장 가까운 사람(어깨너비 단위). 처음(또는 TRACK_LOST_SEC 넘게 놓친 뒤)에는
//     가장 큰 사람(어깨너비가 가장 넓음 = 카메라에 가까움) — 녹화는 발표자 혼자 있는 기준 2분으로 시작한다(촬영 규칙)
//     얼굴은 발표자 코에 가장 가까운 얼굴, 손은 손목이 발표자 손목에 가까운 손(자세를 따로 훑을 때는 hint의 코·손목)
// f.people = 이 장면에서 찾은 몸 수(2 이상 = 다른 사람이 보임). 고를 사람이 하나뿐이면 예전과 같은 결과
const MAX_PEOPLE = 3, TRACK_LOST_SEC = 2, HAND_MAX_SW = 1.5; // 설계값(근거 기록 없음): 놓친 뒤 다시 고르기까지 2초, 손목에서 어깨너비 1.5배 안의 손만
let track = null; // {mid:[x,y], sw, t} 직전 발표자
const mid2 = (l) => [(l[11].x + l[12].x) / 2, (l[11].y + l[12].y) / 2];
const swOf = (l) => Math.hypot(l[11].x - l[12].x, l[11].y - l[12].y) || 0.01;
function choosePerson(lms, t) {
  if (!lms?.length) return -1;
  if (lms.length === 1) return 0;
  if (track && t - track.t <= TRACK_LOST_SEC) {
    let best = 0, bd = Infinity;
    lms.forEach((l, i) => { const m = mid2(l), d = Math.hypot(m[0] - track.mid[0], m[1] - track.mid[1]) / track.sw; if (d < bd) { bd = d; best = i; } });
    return best;
  }
  let best = 0;
  lms.forEach((l, i) => { if (swOf(l) > swOf(lms[best])) best = i; });
  return best;
}
// 결과 묶음(여러 사람·여러 손)에서 i번째만 남긴 사본
const pick = (res, i, keys) => Object.fromEntries(keys.map((k) => [k, res?.[k]?.[i] != null ? [res[k][i]] : []]));

function detect(bitmap, t, hint, research = false) {
  const ts = Math.max(Math.round(t * 1000) + 1, lastTs + 1);
  lastTs = ts;
  const aspect = bitmap.width / bitmap.height;
  // 올린 모델의 칸만 채운다. 모델을 따로 돌리면(only) 결과를 같은 t로 합친다 (실행순서와_부하.pdf, 구현기록 43)
  const f = { t: Math.round(t * 100) / 100 };
  const lm = { face: null, pose: null, hands: [] };
  const raw = research ? {} : null;

  // 상반신을 먼저 본다 — 얼굴을 못 찾았을 때 코 위치로 잘라 다시 찾으려고(구현기록 67). 모델끼리는 서로 영향이 없어 순서만 바뀜
  const pr = pose ? pose.detectForVideo(bitmap, ts) : null;
  if (pose) f.pose = false;
  const pi = choosePerson(pr?.landmarks, t);
  const pl = pi >= 0 ? pr.landmarks[pi] : null;
  if (pose && pr) f.people = pr.landmarks?.length || 0;
  if (pl) {
    track = { mid: mid2(pl), sw: swOf(pl), t };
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
    // 맥락 판정용 두 칸(구현기록 180, 연구 모드가 아니어도 늘 보냄 — 장면당 숫자 2개):
    //   hy = 엉덩이 중심 높이(화면 y, 엉덩이 둘 다 보일 때만) — 가리키는 손이 엉덩이보다 위인가
    //   tw = 몸 방향(°) = 3D 어깨(엉덩이 기준 미터)의 앞뒤 차이 atan2(왼어깨 z − 오른어깨 z, 왼어깨 x − 오른어깨 x).
    //        카메라를 보면 0, 슬라이드 쪽으로 돌면 커짐. 얼굴을 못 찾을 만큼 돌아서도 몸 점은 이어져 '슬라이드 쪽 보기'를 안다
    if (vis(23) > 0.3 && vis(24) > 0.3) f.hy = Math.round(((pl[23].y + pl[24].y) / 2) * 1e4) / 1e4;
    const wl = pr.worldLandmarks?.[pi];
    if (wl?.[11] && wl?.[12]) f.tw = Math.round((Math.atan2(wl[11].z - wl[12].z, wl[11].x - wl[12].x) * 1800) / Math.PI) / 10;
    lm.pose = pl.map((q) => [q.x, q.y, q.visibility ?? 0]);
    if (raw) { raw.pose = pts(pl, true, true); raw.pose_world = pts(pr.worldLandmarks?.[pi]); }
  } else if (pose) Object.assign(f, { g: null, gObs: false, gQ: 0 });

  let fr = face ? face.detectForVideo(bitmap, ts) : null;
  if (face) f.face = false;
  // 얼굴이 여럿이면 발표자 코(같은 장면 자세 또는 hint)에 가장 가까운 것(얼굴 점 1번 = 코끝)
  const nose = f.nose || hint?.nose;
  if (fr?.faceLandmarks?.length > 1) f.faces = fr.faceLandmarks.length; // 얼굴이 2개 이상 보였으면 남긴다(다른 사람 표시)
  if (fr?.faceLandmarks?.length > 1 && nose) {
    let best = 0, bd = Infinity;
    fr.faceLandmarks.forEach((l, i) => { const d = Math.hypot(l[1].x - nose[0], l[1].y - nose[1]); if (d < bd) { bd = d; best = i; } });
    fr = pick(fr, best, ["faceLandmarks", "faceBlendshapes", "facialTransformationMatrixes"]);
  }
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
    if (raw) {
      raw.face_bs = cats.map((c) => r4(c.score));
      if (!detect.namesSent && cats.length) { raw.face_bs_names = cats.map((c) => c.categoryName); detect.namesSent = true; } // 이름은 처음 한 번만
      raw.face_mat = Array.from(fr.facialTransformationMatrixes?.[0]?.data || []).map(r4);
      if (crop) raw.face_crop = true;
    }
  }

  if (hand) {
    let h = hand.recognizeForVideo(bitmap, ts);
    // 발표자 손목(같은 장면 자세 또는 hint)에 가까운 손 2개만, 그리고 손목에서 어깨너비 HAND_MAX_SW배보다 먼 손은 버린다(손 점 0번 = 손목).
    // 거리로 버리기 전에는 시험 영상(구현기록 77)에서 발표자 손이 안 보인 장면에 다른 사람 손이 2번 남았다
    const wr = [f.lw || hint?.lw, f.rw || hint?.rw].filter(Boolean);
    const ls = f.ls || hint?.ls, rs = f.rs || hint?.rs;
    const sw = ls && rs ? Math.hypot(ls[0] - rs[0], ls[1] - rs[1]) : 0;
    if ((h.landmarks || []).length && wr.length && sw) {
      const dist = (l) => Math.min(...wr.map((w) => Math.hypot(l[0].x - w[0], l[0].y - w[1])));
      const order = h.landmarks.map((l, i) => [dist(l), i]).filter(([d]) => d <= HAND_MAX_SW * sw)
        .sort((a, b) => a[0] - b[0]).slice(0, 2).map(([, i]) => i);
      const keys = ["landmarks", "worldLandmarks", "gestures", "handedness", "handednesses"];
      h = Object.fromEntries(keys.map((k) => [k, h[k] ? order.map((i) => h[k][i]) : undefined]));
    }
    const hands = (h.landmarks || []).map((landmarks, i) => ({
      landmarks, category: h.gestures[i]?.[0]?.categoryName || "None", score: h.gestures[i]?.[0]?.score || 0,
    }));
    const hi = interpretHands(hands);
    Object.assign(f, { hk: hi.kinds, hObs: hi.observable, hs: Object.fromEntries(Object.entries(hi.scores).map(([k, v]) => [k, r3(v)])) });
    // 손 요약 hd(구현기록 180): 발표자 손마다 [손목 x, 손목 y, 쥔 정도, 코에 가장 가까운 손끝 x, y].
    //   쥔 정도 = 손끝(8·12·16·20)-손목 평균 거리 ÷ 손바닥 길이(손목-중지 뿌리 9) — 작을수록 주먹(마이크를 쥔 손).
    //   얼굴 만지기는 손목이 아니라 손끝이 얼굴에 닿았는지로, 마이크는 쥔 손이 입 아래에 머무는지로 본다(motion.face_touch_events).
    //   손 모델을 돌린 장면에만 생긴다(손을 못 찾으면 []) — 칸이 없으면 엔진은 예전 손목 규칙을 쓴다
    const nz = f.nose || hint?.nose;
    f.hd = (h.landmarks || []).map((l) => {
      const dd = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
      const tips = [8, 12, 16, 20].map((i) => l[i]);
      const fist = tips.reduce((acc, q) => acc + dd(l[0], q), 0) / 4 / (dd(l[0], l[9]) || 0.01);
      const tip = nz ? tips.reduce((b, q) => (Math.hypot(q.x - nz[0], q.y - nz[1]) < Math.hypot(b.x - nz[0], b.y - nz[1]) ? q : b)) : l[8];
      return [r4(l[0].x), r4(l[0].y), Math.round(fist * 100) / 100, r4(tip.x), r4(tip.y)];
    });
    lm.hands = hands.map((x) => x.landmarks.map((q) => [q.x, q.y]));
    if (raw) {
      const side = h.handedness || h.handednesses || [];
      raw.hands = (h.landmarks || []).map((l, i) => ({
        side: side[i]?.[0]?.categoryName || null, pts: pts(l), world: pts(h.worldLandmarks?.[i]),
        gesture: h.gestures[i]?.[0]?.categoryName || "None",
      }));
    }
  }
  return { frame: f, landmarks: lm, raw };
}

self.onmessage = async ({ data }) => {
  try {
    if (data.type === "init") {
      if (data.base) BASE = new URL(data.base.endsWith("/") ? data.base : data.base + "/", self.location.href).href;
      // only: 이 Worker가 올릴 모델 하나("face" | "pose" | "hand"). 없으면 예전처럼 모두(카메라 연습은 한꺼번에)
      const want = (k) => !data.only || data.only === k;
      const used = [];
      let d;
      if (want("face")) {
        [face, d] = await make(FaceLandmarker, "face_landmarker.task", { numFaces: MAX_PEOPLE, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true }); // 여럿 찾고 발표자 고르기(구현기록 77)
        used.push(`Face ${d}`);
        // 자른 장면용(IMAGE 모드, 위 설명). 실패해도 감지는 예전처럼 돈다
        try {
          [faceCrop] = await make(FaceLandmarker, "face_landmarker.task", { numFaces: 1, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true, runningMode: "IMAGE" });
          used.push("Face crop");
        } catch { faceCrop = null; }
      }
      if (want("pose")) {
        [pose, d] = await make(PoseLandmarker, `pose_landmarker_${data.pose || "lite"}.task`, { numPoses: MAX_PEOPLE });
        used.push(`Pose ${data.pose || "lite"} ${d}`);
      }
      if (data.hands && want("hand")) {
        [hand, d] = await make(GestureRecognizer, "gesture_recognizer.task", { numHands: MAX_PEOPLE * 2 - 2 }); // 4개 찾고 발표자 손 2개만
        used.push(`Gesture ${d}`);
      }
      self.postMessage({ type: "ready", models: used });
    } else if (data.type === "frame") {
      const started = performance.now();
      try {
        const out = detect(data.bitmap, data.t, data.hint, !!data.research);
        self.postMessage({ type: "result", ...out, ms: Math.round(performance.now() - started) });
      } finally { data.bitmap.close(); }
    }
  } catch (e) {
    self.postMessage({ type: "error", message: e.message || String(e) });
  }
};
