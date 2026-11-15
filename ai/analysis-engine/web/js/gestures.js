// 제스처 종류 판정 + 대본 태그 실행 판정 + 실시간 전사 도우미.
// 출처: 팀원이 만든 gesture-script-demo(Cue)의 src/analysis.js, vision-analysis.js, live-analysis.js.
// 판정 규칙과 기준값은 Cue와 같게 두고, 우리 10Hz 프레임 형식(detect.js)에 맞게 옮겼다.
// 같은 판정을 서버에서도 하므로 analysis/script.py와 함께 고친다 (tools/test_script.py가 둘을 대조).

export const BODY_GESTURES = { raise: "손 들기", spread: "양손 펼치기", extend: "팔 뻗기" };
export const HAND_GESTURES = { open_palm: "손바닥 펼침", pointing_up: "검지 들기" };
export const GESTURES = { ...BODY_GESTURES, ...HAND_GESTURES };
export const FACE_COEFFICIENTS = [
  ["mouthSmileLeft", "왼쪽 입꼬리"], ["mouthSmileRight", "오른쪽 입꼬리"], ["eyeBlinkLeft", "왼쪽 눈 감김"],
  ["eyeBlinkRight", "오른쪽 눈 감김"], ["jawOpen", "입 벌어짐"], ["browInnerUp", "눈썹 올라감"],
];
export const STATUS = {
  on_time: ["제때 함", "good"], early: ["일찍 함", "warn"], late: ["늦게 함", "warn"], held: ["앞 동작 유지", "info"],
  missing: ["안 함", "bad"], unknown: ["확인 불가", "info"], speech_missing: ["대사 못 찾음", "info"],
  ambiguous: ["구간 모호", "info"], pending_speech: ["발언 대기", "info"], pending_gesture: ["동작 확인 중", "info"],
  speech_unknown: ["전사 실패", "info"],
};

// ── 대본 ─────────────────────────────────────────────
// 한 줄에 대사 하나, 동작할 줄 앞에 [손 들기] 같은 태그. [슬라이드 N]·제목(#)·빈 줄은 건너뛴다.
export function parseScript(text) {
  const aliases = Object.fromEntries(Object.entries(GESTURES).flatMap(([k, label]) => [[k, k], [label, k]]));
  return text.split(/\r?\n/).map((s) => s.trim())
    .filter((s) => s && !s.startsWith("#") && !s.startsWith(">") && !/^\[슬라이드[^\]]*\]$/.test(s) && s !== "---")
    .map((line, i) => {
      const m = line.match(/^\[([^\]]+)\]\s*(.*)$/);
      const key = m && aliases[m[1]];
      return { id: `G${String(i + 1).padStart(2, "0")}`, text: (m ? m[2] : line).replace(/\/+/g, " ").trim(), gesture: key || "none", invalid: !!m && !key };
    });
}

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

// 프레임 → 동작 구간. 몸(g)과 손(hk)은 따로 센다. 0.5초 넘게 끊기면 다른 동작.
export function extractEvents(frames, duration = Infinity) {
  const out = [];
  const collect = (list, type, channel, present, quality) => {
    let a = null, n = 0;
    const close = () => {
      if (a && a.hits >= 3 && a.last - a.start >= 0.25)
        out.push({ id: `${channel[0].toUpperCase()}-${type}-${++n}`, type, channel, start: a.start, end: Math.min(duration, a.last + 0.1), confidence: a.score / a.hits });
      a = null;
    };
    for (const f of list) {
      if (a && (!present(f) || f.t - a.last > 0.5)) close();
      if (present(f)) { a ??= { start: f.t, last: f.t, hits: 0, score: 0 }; a.last = f.t; a.hits++; a.score += quality(f); }
    }
    close();
  };
  const body = frames.filter((f) => f.g !== undefined), hand = frames.filter((f) => f.hk !== undefined);
  for (const type of Object.keys(BODY_GESTURES)) collect(body, type, "pose", (f) => f.g === type, (f) => f.gQ || 0);
  for (const type of Object.keys(HAND_GESTURES)) collect(hand, type, "hand", (f) => f.hk.includes(type), (f) => f.hs?.[type] || 0);
  return out.sort((a, b) => a.start - b.start || a.id.localeCompare(b.id));
}

// ── 대본 ↔ 실제 발언 정렬 ────────────────────────────
const norm = (s) => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
function dice(a, b) {
  if (a === b) return 1;
  if (a.length < 2 || b.length < 2) return 0;
  const map = new Map();
  for (let i = 0; i < a.length - 1; i++) map.set(a.slice(i, i + 2), (map.get(a.slice(i, i + 2)) || 0) + 1);
  let hit = 0;
  for (let i = 0; i < b.length - 1; i++) { const s = b.slice(i, i + 2); if (map.get(s) > 0) { hit++; map.set(s, map.get(s) - 1); } }
  return (2 * hit) / (a.length + b.length - 2);
}
function similarity(a, b) {
  const d = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    let diag = d[0]; d[0] = i;
    for (let j = 1; j <= b.length; j++) { const prev = d[j]; d[j] = Math.min(d[j] + 1, d[j - 1] + 1, diag + (a[i - 1] === b[j - 1] ? 0 : 1)); diag = prev; }
  }
  return 1 - d[b.length] / Math.max(a.length, b.length, 1);
}
// words: [{word,start,end}] (서버 Whisper 단어 시각)
export function alignScript(plans, words) {
  const units = words.filter((w) => norm(w.word) && Number.isFinite(w.start)).sort((a, b) => a.start - b.start);
  let cursor = 0;
  return plans.map((plan) => {
    const target = norm(plan.text);
    if (target.length < 4) return { ...plan, match: null, reason: "대사가 너무 짧아 안정적으로 찾을 수 없습니다." };
    let cands = [];
    for (let i = cursor; i < units.length; i++) {
      let text = "";
      for (let j = i; j < Math.min(units.length, i + 80); j++) {
        text += norm(units[j].word);
        if (text.length > target.length * 1.6 + 5) break;
        if (text.length >= target.length * 0.65) cands.push({ i, j, rough: dice(target, text), normalized: text });
      }
    }
    cands.sort((a, b) => b.rough - a.rough || a.i - b.i);
    cands = cands.slice(0, 60).map((x) => ({ ...x, score: similarity(target, x.normalized) })).sort((a, b) => b.score - a.score || a.i - b.i);
    const best = cands[0];
    if (!best || best.score < 0.72) return { ...plan, match: null, reason: "실제 발언에서 충분히 비슷한 대사를 찾지 못했습니다." };
    const repeats = cands.find((c) => c.score >= best.score - 0.025 && (c.i > best.j || c.j < best.i));
    const plannedRepeats = plans.filter((p) => norm(p.text) === target).length > 1;
    if (repeats && !plannedRepeats) return { ...plan, match: null, ambiguous: true, reason: "같은 대사가 여러 번 들려 구간이 모호합니다." };
    const chosen = plannedRepeats ? cands.filter((c) => c.score >= best.score - 0.025).sort((a, b) => a.i - b.i)[0] : best;
    cursor = chosen.j + 1;
    return { ...plan, match: { start: units[chosen.i].start, end: units[chosen.j].end, score: Math.round(chosen.score * 100) / 100, text: units.slice(chosen.i, chosen.j + 1).map((x) => x.word).join(" ") } };
  });
}

// 태그마다: 대사 구간(앞 before초 ~ 뒤 after초) 안에 그 동작이 시작됐는가
export function evaluateScript(plans, words, frames, duration, { before = 1, after = 0.7 } = {}) {
  const events = extractEvents(frames, duration);
  const used = new Set();
  return alignScript(plans, words).filter((p) => p.gesture !== "none").map((p) => {
    if (!p.match) return { ...p, status: p.ambiguous ? "ambiguous" : "speech_missing" };
    const start = Math.max(0, p.match.start - before), end = Math.min(duration, p.match.end + after);
    const hand = p.gesture in HAND_GESTURES, subject = hand ? "양손" : "양팔";
    const inWin = frames.filter((f) => f.t >= start && f.t <= end);
    const obs = inWin.filter((f) => (hand ? f.hObs : f.gObs)).length;
    const coverage = Math.round(Math.min(1, obs / Math.max(1, inWin.length, (end - start) * 5)) * 100) / 100;
    const w = { coverage, window: { start, end } };
    const available = events.filter((e) => e.type === p.gesture && !used.has(e.id));
    const ontime = available.filter((e) => e.start >= start && e.start <= end).sort((a, b) => Math.abs(a.start - p.match.start) - Math.abs(b.start - p.match.start))[0];
    if (ontime) { used.add(ontime.id); return { ...p, ...w, status: "on_time", event: ontime, reason: "대사를 말하는 동안 동작을 시작했습니다." }; }
    const held = events.find((e) => e.type === p.gesture && e.start < start && e.end > start);
    const near = available.map((e) => ({ e, gap: e.start < start ? start - e.start : e.start - end })).filter((x) => x.gap <= 3).sort((a, b) => a.gap - b.gap)[0]?.e;
    const ev = near || held;
    if (ev && !used.has(ev.id)) {
      used.add(ev.id);
      return { ...p, ...w, status: ev.start < start ? "early" : "late", event: ev, reason: ev.start < start ? "대사보다 먼저 동작을 시작했습니다." : "대사가 끝난 뒤에 동작을 시작했습니다." };
    }
    if (coverage < 0.8) return { ...p, ...w, status: "unknown", reason: `${subject}이 화면에 충분히 보이지 않아(${Math.round(coverage * 100)}%) 안 했다고 판정하지 않습니다.` };
    if (held && used.has(held.id)) return { ...p, ...w, status: "held", event: held, reason: "앞 대사에서 시작한 동작을 계속 유지했습니다." };
    return { ...p, ...w, status: "missing", reason: `${subject}이 잘 보였지만 이 대사에서 계획한 동작이 없었습니다.` };
  });
}

// 실시간: 아직 전사가 안 왔거나 허용 시간이 안 지난 태그는 '대기'로 둔다
export function evaluateLive(plans, words, frames, now, { finished = false, failedChunks = 0, after = 0.7 } = {}) {
  return evaluateScript(plans, words, frames, now, { after }).map((r) => {
    if (!finished && !r.match) return { ...r, status: "pending_speech", reason: "이 대사의 전사를 기다리는 중입니다." };
    if (!finished && r.match && now < r.match.end + after + 0.4 && r.status !== "on_time") return { ...r, status: "pending_gesture", reason: "대사 뒤 허용 시간까지 동작을 확인하는 중입니다." };
    if (finished && !r.match && failedChunks) return { ...r, status: "speech_unknown", reason: "전사하지 못한 음성 구간이 있어 확정할 수 없습니다." };
    return r;
  });
}

// ── 실시간 전사용 음성 구간 나누기 ───────────────────────
export function resamplePCM16(samples, rate) {
  const length = Math.round((samples.length * 16000) / rate), out = new ArrayBuffer(length * 2), view = new DataView(out);
  for (let i = 0; i < length; i++) {
    const at = (i * rate) / 16000, a = Math.floor(at), mix = at - a;
    const s = Math.max(-1, Math.min(1, (samples[a] || 0) * (1 - mix) + (samples[Math.min(a + 1, samples.length - 1)] || 0) * mix));
    view.setInt16(i * 2, Math.round(s * (s < 0 ? 32768 : 32767)), true);
  }
  return out;
}

// 소리 크기로 자르는 구간 나누기. 서버 VAD가 한 번 더 거른다.
// 11/12 기준 측정(구현기록 54): 0.7초 쉬면 닫던 예전 방식은 조각이 2~3초라 Whisper 호출 비용(조각당 약 4.5초)이 쌓여 녹화를 못 따라갔다.
// → 쉬어도 minSec(15초) 전에는 닫지 않고, maxSec(30초)마다 0.5초 겹쳐 자른다.
// 말소리 기준: 고정 0.012는 목소리가 작으면 거의 못 넘는다 → adaptive면 최근 10초 소리 크기의 20% 지점(소음 바닥) × 3, 0.002~0.012 (구현기록 55)
export class SpeechChunks {
  // overlap: 말 멈춤에서 끊을 때 앞 조각 끝 overlap초를 다음 조각 앞에 다시 붙인다. 겹친 곳은 뒤 조각 단어를 쓴다(spliceLiveWords).
  // 뒤 조각이 멈춤 뒤 말까지 보고 받아 적어 문장 끝 여부와 첫머리 군말이 더 맞다 (구현기록 56)
  constructor({ rate, threshold = 0.012, minSec = 15, maxSec = 30, adaptive = true, overlap = 2.5, onChunk }) {
    Object.assign(this, { rate, threshold, minSec, maxSec, adaptive, overlap, onChunk });
    this.pre = []; this.parts = []; this.active = false; this.lastVoice = 0; this.voiced = 0; this.lastEnd = 0; this.preSeconds = 0.25;
    this.hist = [];
  }
  push(samples, start) {
    const end = start + samples.length / this.rate;
    let power = 0;
    for (const x of samples) power += x * x;
    const rms = Math.sqrt(power / samples.length);
    if (this.adaptive) {
      this.hist.push(rms);
      if (this.hist.length > Math.round((10 * this.rate) / samples.length)) this.hist.shift();
      const sorted = [...this.hist].sort((a, b) => a - b);
      const floor = sorted[Math.floor(0.2 * (sorted.length - 1))];
      // 처음 3초는 소음 바닥을 알 수 없어 가장 낮은 기준(0.002)으로 — 바로 말을 시작해도 앞부분이 빠지지 않게(침묵이 섞여도 서버 VAD가 거름)
      const warm = this.hist.length * samples.length < 3 * this.rate;
      this.threshold = warm ? 0.002 : Math.min(0.012, Math.max(0.002, floor * 3));
    }
    const voice = rms >= this.threshold;
    if (this.lastEnd && start - this.lastEnd > 0.3) { this.flush(); this.pre = []; }
    this.lastEnd = end;
    const block = { samples, start, end };
    if (!this.active) {
      this.pre.push(block);
      while (this.pre.length > 1 && start - this.pre[0].end > this.preSeconds) this.pre.shift();
      if (!voice) return;
      this.parts = this.pre; this.pre = []; this.active = true; this.voiced = 0; this.preSeconds = 0.25;
    } else this.parts.push(block);
    if (voice) { this.lastVoice = end; this.voiced += samples.length / this.rate; }
    if (end - this.lastVoice >= 0.7 && end - this.parts[0].start >= this.minSec) {
      const tail = this.overlap ? this.parts.filter((p) => p.end >= end - this.overlap) : [];
      this.flush();
      // 멈춤이 3초 더 이어져도 앞 조각 끝이 남게(긴 멈춤 앞 단어를 다음 조각이 문맥과 함께 다시 받아 적도록)
      if (tail.length) { this.pre = tail; this.preSeconds = this.overlap + 3; }
    } else if (end - this.parts[0].start >= this.maxSec) {
      const keep = Math.max(0.5, this.overlap), tail = this.parts.filter((p) => p.end >= end - keep);
      this.flush(); this.pre = tail; this.preSeconds = keep;
    }
  }
  flush() {
    if (this.active && this.voiced >= 0.15 && this.parts.length) {
      const start = this.parts[0].start, end = this.parts.at(-1).end;
      const samples = new Float32Array(Math.round((end - start) * this.rate));
      for (const p of this.parts) {
        const at = Math.max(0, Math.round((p.start - start) * this.rate));
        samples.set(p.samples.subarray(0, Math.max(0, samples.length - at)), at);
      }
      this.onChunk({ start, end, pcm: resamplePCM16(samples, this.rate) });
    }
    this.parts = []; this.active = false; this.voiced = 0;
  }
}

// 조각 단어 이어 붙이기 (analysis/audio.py splice_words와 같은 규칙, 구현기록 56).
// 앞 조각과 겹치면, 두 조각이 같은 때를 받아 적은 곳은 뒤 조각 단어를 쓰고 뒤 조각이 비워 둔 곳은 앞 조각 단어를 둔다.
// 새 조각 맨 앞 0.5초(겹친 길이가 1초보다 짧으면 그 절반)는 쓰지 않는다. 겹치지 않으면 낱말·시각이 같은 것만 걸러 합친다
const mid = (w) => (w.start + w.end) / 2;
export function spliceLiveWords(existing, incoming, start, end, prevEnd) {
  if (prevEnd == null || start >= prevEnd) {
    const added = incoming.filter((w) => !existing.some((p) => norm(p.word) === norm(w.word) && Math.min(p.end, w.end) - Math.max(p.start, w.start) > 0 && Math.abs(mid(p) - mid(w)) < 0.35));
    return [...existing, ...added].sort((a, b) => a.start - b.start);
  }
  const cut = start + Math.min(0.5, (prevEnd - start) / 2);
  const fresh = incoming.filter((w) => mid(w) >= cut);
  const kept = existing.filter((p) => !fresh.some((w) => Math.min(p.end, w.end) - Math.max(p.start, w.start) > 0));
  return [...kept, ...fresh].sort((a, b) => a.start - b.start);
}

// ── SRT 자막 ────────────────────────────────────────
const stamp = (t) => {
  const ms = Math.round(t * 1000), h = Math.floor(ms / 3600000), m = Math.floor((ms % 3600000) / 60000), s = Math.floor((ms % 60000) / 1000);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")},${String(ms % 1000).padStart(3, "0")}`;
};
export const toSrt = (sentences) => sentences.map((s, i) => `${i + 1}\n${stamp(s.start)} --> ${stamp(s.end)}\n${s.text}\n`).join("\n");
