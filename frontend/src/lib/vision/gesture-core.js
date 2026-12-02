// 자동 복사본 — 원본: ai/analysis-engine/web/js/vision/gesture-core.js
// 직접 고치지 말 것. 원본을 고친 뒤 ai/analysis-engine/tools/sync_vision_to_frontend.sh를 돌린다.
// 감지 Worker가 쓰는 판정만 모은 파일: 손짓 종류(몸 33점 → 손 들기·양손 펼치기·팔 뻗기), 손 모양(손바닥 펼침·검지 들기), 표정 계수 이름.
// 왜 따로: 팀 React 앱도 같은 감지를 써야 해서(React_감지_연결안_1129, 고도화 22번) 감지에 필요한 것만 web/js/vision/에 모았다.
//   tools/sync_vision_to_frontend.sh가 이 폴더를 frontend/src/lib/vision/으로 복사한다 → 여기서 고치고 스크립트를 다시 돌린다.
// 출처: 팀원이 만든 gesture-script-demo(Cue)의 src/analysis.js. 판정 규칙과 기준값은 Cue와 같고, 예전엔 gestures.js에 있었다(내용 그대로 옮김).
// 같은 판정을 서버에서도 하므로 analysis/script.py와 함께 고친다 (tools/test_script.py가 둘을 대조).
// 이 파일은 DOM·MediaPipe를 쓰지 않는다(Worker·화면 어디서나 import 가능).

export const BODY_GESTURES = { raise: "손 들기", spread: "양손 펼치기", extend: "팔 뻗기" };
export const HAND_GESTURES = { open_palm: "손바닥 펼침", pointing_up: "검지 들기" };
export const GESTURES = { ...BODY_GESTURES, ...HAND_GESTURES };
export const FACE_COEFFICIENTS = [
  ["mouthSmileLeft", "왼쪽 입꼬리"], ["mouthSmileRight", "오른쪽 입꼬리"], ["eyeBlinkLeft", "왼쪽 눈 감김"],
  ["eyeBlinkRight", "오른쪽 눈 감김"], ["jawOpen", "입 벌어짐"], ["browInnerUp", "눈썹 올라감"],
];

// ── 몸 제스처 (Pose 33점 → 손 들기/양손 펼치기/팔 뻗기) ──────────────
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
function angle(a, b, c) {
  const u = { x: a.x - b.x, y: a.y - b.y }, v = { x: c.x - b.x, y: c.y - b.y };
  return (Math.acos(Math.max(-1, Math.min(1, (u.x * v.x + u.y * v.y) / (Math.hypot(u.x, u.y) * Math.hypot(v.x, v.y) || 1)))) * 180) / Math.PI;
}
export function classifyPose(landmarks, aspect = 1) {
  if (!landmarks?.length) return { kind: null, observable: false, quality: 0 };
  const p = landmarks.map((x) => ({ ...x, x: x.x * aspect }));
  const visible = (i) => p[i] && (p[i].visibility ?? 0) >= 0.6 && p[i].x >= 0 && p[i].x <= aspect && p[i].y >= 0 && p[i].y <= 1;
  if (!visible(11) || !visible(12)) return { kind: null, observable: false, quality: 0 };
  const scale = dist(p[11], p[12]);
  if (scale < 0.06) return { kind: null, observable: false, quality: 0 };
  const arms = [[11, 13, 15], [12, 14, 16]].map(([s, e, w]) => ({ s: p[s], e: p[e], w: p[w], visible: [s, e, w].every(visible) }));
  const mid = (p[11].x + p[12].x) / 2;
  for (const a of arms) {
    a.raised = a.visible && a.w.y < a.s.y - scale * 0.28;
    a.out = a.visible && (a.w.x - mid) * (a.s.x - mid) > 0 && Math.abs(a.w.x - a.s.x) > scale * 0.48 && Math.abs(a.w.y - a.s.y) < scale * 0.85;
    a.extended = a.out && angle(a.s, a.e, a.w) > 145 && dist(a.w, a.s) > scale * 0.9;
  }
  const observable = arms.every((a) => a.visible);
  const spread = observable && arms.every((a) => a.out) && dist(arms[0].w, arms[1].w) > scale * 2.1;
  const kind = spread ? "spread" : arms.some((a) => a.raised) ? "raise" : arms.some((a) => a.extended) ? "extend" : null;
  return { kind, observable, quality: Math.min(...[11, 12, 13, 14, 15, 16].filter(visible).map((i) => p[i].visibility ?? 0)) };
}

// ── 손 모양 (Gesture Recognizer → 손바닥 펼침/검지 들기) ─────────────
const inFrame = (p) => p && Number.isFinite(p.x) && Number.isFinite(p.y) && p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1;
export function interpretHands(hands, threshold = 0.65) {
  const categories = { Open_Palm: "open_palm", Pointing_Up: "pointing_up" };
  const detected = hands.map((h) => {
    const xs = h.landmarks.map((p) => p.x), ys = h.landmarks.map((p) => p.y);
    const usable = h.landmarks.length === 21 && h.landmarks.every(inFrame) && Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) >= 0.04;
    return { ...h, usable, kind: usable && h.score >= threshold ? categories[h.category] || null : null };
  });
  return {
    kinds: [...new Set(detected.map((h) => h.kind).filter(Boolean))],
    // 한 손이 안 보이는 것은 '두 손 다 안 했다'는 근거가 아니다
    observable: detected.length === 2 && detected.every((h) => h.usable && h.score >= threshold),
    scores: Object.fromEntries(Object.keys(HAND_GESTURES).map((k) => [k, Math.max(0, ...detected.filter((h) => h.kind === k).map((h) => h.score))])),
  };
}

