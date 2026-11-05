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

export function handNearFace(f, r) {
  if (!f.pose || !f.nose) return false;
  const sw = dist(f.ls, f.rs) || 0.2;
  return ["lw", "rw"].some((s) => f[s + "Vis"] >= r.wrist_visibility && dist(f[s], f.nose) / sw < r.face_touch_dist);
}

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

    const front = frame ? gazeFront(frame, this.mr) : true;
    this.gazeAwaySince = front ? null : this.gazeAwaySince ?? t;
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
