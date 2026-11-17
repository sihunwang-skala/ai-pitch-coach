// 실시간 처리: 음성(음량·말 속도)과 모션 프레임을 받아 rubric.json의 realtime 규칙으로 알림을 낸다.
import { SyllableCounter, rmsDb, FRAME_MS } from "./syllable.js";

export class LiveAudio {
  // source: MediaStreamAudioSourceNode 또는 MediaElementAudioSourceNode
  constructor(ctx, source) {
    this.ctx = ctx;
    this.raw = ctx.createAnalyser();
    this.raw.fftSize = 2048;
    const bp = ctx.createBiquadFilter();
    bp.type = "bandpass";
    bp.frequency.value = 1000;
    bp.Q.value = 0.6;
    this.band = ctx.createAnalyser();
    this.band.fftSize = 2048;
    source.connect(this.raw);
    source.connect(bp).connect(this.band);
    this.n = Math.round((ctx.sampleRate * FRAME_MS) / 1000);
    this.bufRaw = new Float32Array(this.raw.fftSize);
    this.bufBand = new Float32Array(this.band.fftSize);
    this.counter = new SyllableCounter();
    this.db = -100;
  }

  start(clock) {
    this.timer = setInterval(() => {
      this.raw.getFloatTimeDomainData(this.bufRaw);
      this.band.getFloatTimeDomainData(this.bufBand);
      const L = this.bufRaw.length;
      this.db = rmsDb(this.bufRaw.subarray(L - this.n));
      this.counter.push(rmsDb(this.bufBand.subarray(L - this.n)), clock() * 1000);
    }, FRAME_MS);
  }

  stop() {
    clearInterval(this.timer);
  }

  get voiced() {
    return this.counter.isVoiced();
  }
}

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

export function gazeFront(f, r) {
  return f.face && Math.abs(f.yaw) < r.gaze_yaw_deg && Math.abs(f.pitch) < r.gaze_pitch_deg;
}

// 고개 높이 = (어깨 중심 y − 코 y) ÷ 그 장면 어깨너비. 어깨가 겹치거나(옆으로 돎) 많이 기울면 null (motion.head_drops와 같음)
export function headHeight(f, r) {
  if (!f?.pose || !f.nose || !f.ls || !f.rs) return null;
  const w = Math.abs(f.ls[0] - f.rs[0]);
  if (w < 0.02 || Math.abs(f.ls[1] - f.rs[1]) / w >= (r.head_drop_max_tilt ?? 0.3)) return null;
  return ((f.ls[1] + f.rs[1]) / 2 - f.nose[1]) / w;
}

export function handNearFace(f, r) {
  if (!f.pose || !f.nose) return false;
  const sw = dist(f.ls, f.rs) || 0.2;
  return ["lw", "rw"].some((s) => f[s + "Vis"] >= r.wrist_visibility && dist(f[s], f.nose) / sw < r.face_touch_dist);
}

// ── 실시간 시선 기준(구현기록 68): 리포트(motion.py)와 같은 판정을 녹화 중에도 쓴다
//   1) 청중 방향 = 지금까지 얼굴 방향의 중앙값(gaze_baseline). 카메라가 눈높이가 아니면 청중을 봐도 각도가 치우쳐서,
//      예전처럼 카메라 정면(0°) 기준으로 재면 영상 9개 흉내에서 시선 알림 102번 중 95번이 틀렸다
//   2) 고개 숙임 = 코-어깨 높이가 지금까지 중앙값보다 head_drop_down 넘게 낮음(어깨가 head_drop_max_tilt 이상 기울면 판단 안 함)
//   장면이 50개(0.2초 간격 10초) 모이기 전에는 카메라 정면 기준·숙임 판정 없음(예전과 같음). 보정 폭이 gaze_baseline_max_deg를
//   넘으면(처음부터 대본만 봄 등) 보정하지 않는다 — motion.gaze_baseline과 같은 규칙
const median = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[s.length >> 1] : null; };

export class AlertEngine {
  // options.smile_practice: 미소 연습 알림을 켤지 (rubric에서 optional로 표시된 규칙)
  constructor(rubric, options = {}) {
    this.options = options;
    this.faceMissingSince = null;
    this.smileLowSince = null;
    this.rules = rubric.realtime;
    this.mr = rubric.motion_rules;
    this.last = {};
    this.lastAny = -1e9;
    this.gazeAwaySince = null;
    this.handSince = null;
    this.lastVoicedT = null;
    this.voicedDb = []; // [t, db]
    this.baselineDb = null;
    this.calib = [];
    this.fired = [];
    // 히스테리시스("N초째 이어짐"을 셀 때 짧은 끊김을 무시)는 시험했지만 넣지 않았다: 영상 9개 흉내에서
    // 끊김 0.4·0.6·1.0초 무시 모두 맞는 알림은 그대로(1초만 +2)이고 틀린 알림만 늘었다(시선 6 → 7·8·9, 화면 9 → 14·17·19, 구현기록 68)
    this.yaws = []; this.pitches = []; this.heights = []; // 기준을 잡을 지금까지의 값(최근 3000개 = 10분)
    this.base = null; this.baseHeight = null; this.baseAt = -1e9;
  }

  // 지금까지 값으로 청중 방향·평소 고개 높이를 1초마다 다시 잡는다
  calibrate(t, frame) {
    const keep = (a, v) => { a.push(v); if (a.length > 3000) a.shift(); };
    if (frame?.face) { keep(this.yaws, frame.yaw); keep(this.pitches, frame.pitch); }
    const h = headHeight(frame, this.mr);
    if (h != null) keep(this.heights, h);
    if (t - this.baseAt < 1) return;
    this.baseAt = t;
    const lim = this.mr.gaze_baseline_max_deg ?? 30;
    if (this.mr.gaze_baseline && this.yaws.length >= 50) {
      const by = median(this.yaws), bp = median(this.pitches);
      this.base = Math.abs(by) > lim || Math.abs(bp) > lim ? null : [by, bp];
    }
    if (this.mr.head_drop_down != null && this.heights.length >= 50) this.baseHeight = median(this.heights);
  }

  // 이 장면에서 청중을 보나: 기준 방향 차이 + 고개 숙임 (motion.gaze_front·head_drops와 같은 판정)
  // 얼굴이 안 보이고 숙임도 아니면 null = 판단 못 함 → 시선 알림을 세지 않는다(리포트의 "판단 보류"와 같음, 화면 알림이 따로 있음)
  front(frame) {
    if (!frame) return true;
    const mr = this.mr;
    const h = headHeight(frame, mr);
    if (this.baseHeight != null && h != null && h - this.baseHeight < -mr.head_drop_down) return false;
    if (!frame.face) return null;
    if (!this.base) return gazeFront(frame, mr);
    const tol = mr.gaze_baseline_pitch_deg ?? mr.gaze_pitch_deg;
    return Math.abs(frame.yaw - this.base[0]) < mr.gaze_yaw_deg && Math.abs(frame.pitch - this.base[1]) < tol;
  }



  // 0.2초마다 호출. 현재 측정값을 돌려주고, 알림이 나면 fired에 쌓는다.
  // extra.fillers30: 실시간 자막에서 최근 30초에 나온 군말 수
  update(t, audio, frame, extra = {}) {
    const voiced = audio.voiced;
    if (voiced) {
      this.lastVoicedT = t;
      this.voicedDb.push([t, audio.db]);
      if (this.baselineDb == null) {
        this.calib.push(audio.db);
        // 처음 말한 8초(0.2초 × 40)의 중앙값을 이 사람의 평소 음량으로 삼는다
        if (this.calib.length >= 40) this.baselineDb = [...this.calib].sort((a, b) => a - b)[20];
      }
    }
    this.voicedDb = this.voicedDb.filter(([tt]) => tt > t - 4);

    this.calibrate(t, frame);
    const front = this.front(frame);
    this.gazeAwaySince = front === false ? this.gazeAwaySince ?? t : null;
    const near = frame ? handNearFace(frame, this.mr) : false;
    this.handSince = near ? this.handSince ?? t : null;
    // 얼굴이 안 보이는 시간, 미소가 낮은 시간 (출처: Cue의 FaceCoach. 미소 기준 0.35)
    this.faceMissingSince = frame && !frame.face ? this.faceMissingSince ?? t : null;
    this.smileLowSince = frame?.face && frame.smile < 0.35 ? this.smileLowSince ?? t : null;

    const recentDb = this.voicedDb.length >= 8 ? this.voicedDb.reduce((a, [, d]) => a + d, 0) / this.voicedDb.length : null;
    const m = {
      live_spm: audio.counter.spm(),
      gaze_away_sec: this.gazeAwaySince == null ? 0 : t - this.gazeAwaySince,
      volume_below_baseline_db: this.baselineDb != null && recentDb != null ? this.baselineDb - recentDb : 0,
      hand_near_face_sec: this.handSince == null ? 0 : t - this.handSince,
      silence_sec: this.lastVoicedT == null ? 0 : t - this.lastVoicedT,
      speaking: this.lastVoicedT != null && t - this.lastVoicedT < 1,
      face_missing_sec: this.faceMissingSince == null ? 0 : t - this.faceMissingSince,
      smile_low_sec: this.smileLowSince == null ? 0 : t - this.smileLowSince,
      recent_fillers_30s: extra.fillers30 ?? 0,
      baseline_db: this.baselineDb, db: audio.db, gaze_front: front, hand_near_face: near,
    };

    for (const r of this.rules.alerts) {
      const v = m[r.metric];
      if (v == null) continue;
      if (r.optional && !this.options[r.optional]) continue;
      if (r.needs_speech && !m.speaking) continue;
      if (r.after_speech && this.lastVoicedT == null) continue;
      const hit = r.op === ">" ? v > r.value : v < r.value;
      if (!hit) continue;
      if (t - (this.last[r.id] ?? -1e9) < r.cooldown_sec) continue;
      if (t - this.lastAny < this.rules.global_gap_sec) continue;
      this.last[r.id] = t;
      this.lastAny = t;
      this.fired.push({ t: Math.round(t * 10) / 10, id: r.id, message: r.message, value: Math.round(v * 10) / 10 });
    }
    return m;
  }
}
