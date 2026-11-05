// 실시간 말 속도 추정: 음량 봉우리 하나를 음절 하나로 센다 (STT 없이 브라우저에서 바로 계산).
// 한국어 음절은 모음마다 음량이 솟기 때문에 봉우리 수가 음절 수와 비슷하다.
// 사후 분석은 전사문 음절 수를 쓰고, 이 값은 알림용 근사치다. tools/test_syllable.mjs로 보정한다.

export const FRAME_MS = 20;

export class SyllableCounter {
  // 기본값은 예시 음성 2개로 맞춘 값(tools/test_syllable.mjs): 1kHz 대역통과 후 prominence 3dB, 보정 ×1.43,
  // 보정 후 평균 오차 약 40음절/분. 실제 녹음이 생기면 다시 맞춘다.
  constructor({ windowSec = 6, minGapMs = 100, prominenceDb = 3, scale = 1.43, frameMs = FRAME_MS } = {}) {
    this.frameMs = frameMs;
    this.windowSec = windowSec;
    this.minGap = minGapMs;
    this.prom = prominenceDb;
    this.scale = scale;   // 전사문 기준 음절 수와 맞추는 보정 계수
    this.hist = [];       // 최근 10초 dB (잡음 바닥 추정용)
    this.buf = [];        // 봉우리 판정용 최근 프레임 [t, db]
    this.peaks = [];      // 봉우리 시각(ms)
    this.voiced = [];     // [t, 목소리 여부]
    this.floor = -60;
    this.lastPeak = -1e9;
  }

  threshold() {
    return this.floor + 12;
  }

  push(db, t) {
    this.hist.push(db);
    if (this.hist.length > 500) this.hist.shift();
    if (this.hist.length % 25 === 0) {
      const s = [...this.hist].sort((a, b) => a - b);
      this.floor = s[Math.floor(s.length * 0.1)];
    }
    const thr = this.threshold();
    this.voiced.push([t, db > thr]);
    this.buf.push([t, db]);
    if (this.buf.length > 9) this.buf.shift();
    // 가운데 프레임이 앞뒤 4프레임 중 최대이고, 앞쪽 최저점보다 prominence 이상 높으면 봉우리
    if (this.buf.length === 9) {
      const [tc, dc] = this.buf[4];
      const isMax = this.buf.every(([, d], i) => i === 4 || d <= dc);
      const minBefore = Math.min(...this.buf.slice(0, 4).map(([, d]) => d));
      if (isMax && dc > thr && dc - minBefore >= this.prom && tc - this.lastPeak >= this.minGap) {
        this.peaks.push(tc);
        this.lastPeak = tc;
      }
    }
    const cut = t - this.windowSec * 1000;
    while (this.peaks.length && this.peaks[0] < cut) this.peaks.shift();
    while (this.voiced.length && this.voiced[0][0] < cut) this.voiced.shift();
  }

  // 최근 창의 음절/분. 1초 넘는 침묵은 말한 시간에서 뺀다. 말한 시간이 2초 미만이면 null.
  spm() {
    let speak = 0, silentRun = 0;
    for (const [, v] of this.voiced) {
      if (v) {
        speak += this.frameMs + (silentRun < 1000 ? silentRun : 0);
        silentRun = 0;
      } else silentRun += this.frameMs;
    }
    if (speak < 2000) return null;
    return (this.peaks.length * this.scale) / (speak / 60000);
  }

  isVoiced() {
    const last = this.voiced[this.voiced.length - 1];
    return !!(last && last[1]);
  }
}

// 브라우저에서는 BiquadFilterNode(bandpass 1000Hz, Q 0.6)를 쓰고, 테스트에서는 같은 필터를 이 함수로 건다.
export function bandpass(x, sr = 16000, f0 = 1000, Q = 0.6) {
  const w = (2 * Math.PI * f0) / sr, al = Math.sin(w) / (2 * Q), a0 = 1 + al;
  const b0 = al / a0, b2 = -al / a0, a1 = (-2 * Math.cos(w)) / a0, a2 = (1 - al) / a0;
  const y = new Float32Array(x.length);
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  for (let i = 0; i < x.length; i++) {
    const v = b0 * x[i] + b2 * x2 - a1 * y1 - a2 * y2;
    x2 = x1; x1 = x[i]; y2 = y1; y1 = v; y[i] = v;
  }
  return y;
}

export function rmsDb(samples) {
  let s = 0;
  for (let i = 0; i < samples.length; i++) s += samples[i] * samples[i];
  return 10 * Math.log10(s / samples.length + 1e-12);
}
