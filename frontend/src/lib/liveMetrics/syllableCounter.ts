// src/lib/liveMetrics/syllableCounter.ts — 받아쓰기 없이 소리 크기 봉우리로 말 빠르기(음절/분)를 어림함
// 엔진 화면 코드(web/js/syllable.js SyllableCounter·bandpass·rmsDb)에서 옮겨 옴. 엔진 쪽 파일은 12/2에 지워서(#244·#248) 이제 이 파일이 원본
//  - 한국어 음절은 모음마다 소리가 솟아서, 1kHz 둘레만 남긴 소리의 봉우리 수가 음절 수와 비슷함
//  - 예시 음성 2개로 맞춘 값: 봉우리 높이 3dB, 보정 ×1.43, 평균 오차 약 40음절/분 (그때 잰 엔진 tools/test_syllable.mjs도 12/2에 지움)
//  - 리포트의 말 빠르기는 받아 적은 글의 음절 수로 따로 셈. 이 값은 녹화 중 보여 주기용 어림값

export const FRAME_MS = 20; // 소리를 이 길이로 잘라 크기를 잼

// 소리 크기(dBFS). 아주 작으면 -120 근처
export function rmsDb(samples: Float32Array): number {
  let power = 0;
  for (const sample of samples) power += sample * sample;
  return 10 * Math.log10(power / samples.length + 1e-12);
}

// 1kHz 둘레만 남기는 필터 (브라우저 BiquadFilterNode bandpass와 같은 식). 덩어리를 이어서 넣어도 끊기지 않게 앞 값을 기억함
export class Bandpass {
  private readonly b0: number;
  private readonly b2: number;
  private readonly a1: number;
  private readonly a2: number;
  private x1 = 0;
  private x2 = 0;
  private y1 = 0;
  private y2 = 0;

  constructor(rate: number, f0 = 1000, q = 0.6) {
    const w = (2 * Math.PI * f0) / rate;
    const alpha = Math.sin(w) / (2 * q);
    const a0 = 1 + alpha;
    this.b0 = alpha / a0;
    this.b2 = -alpha / a0;
    this.a1 = (-2 * Math.cos(w)) / a0;
    this.a2 = (1 - alpha) / a0;
  }

  run(input: Float32Array): Float32Array {
    const out = new Float32Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const x = input[i] ?? 0;
      const y = this.b0 * x + this.b2 * this.x2 - this.a1 * this.y1 - this.a2 * this.y2;
      this.x2 = this.x1;
      this.x1 = x;
      this.y2 = this.y1;
      this.y1 = y;
      out[i] = y;
    }
    return out;
  }
}

interface SyllableCounterOptions {
  windowSec?: number; // 최근 이만큼의 봉우리로 셈
  minGapMs?: number; // 봉우리 사이 최소 간격
  prominenceDb?: number; // 앞쪽 가장 낮은 곳보다 이만큼 높아야 봉우리
  scale?: number; // 받아 적은 글의 음절 수와 맞추는 보정 계수
}

export class SyllableCounter {
  private readonly windowMs: number;
  private readonly minGap: number;
  private readonly prominence: number;
  private readonly scale: number;
  private history: number[] = []; // 최근 10초 dB (소음 바닥 어림용)
  private recent: [number, number][] = []; // 봉우리 판정용 최근 9장면 [시각 ms, dB]
  private peaks: number[] = []; // 봉우리 시각(ms)
  private voicedFrames: [number, boolean][] = []; // [시각 ms, 말소리인지]
  private floor = -60;
  private lastPeak = -1e9;

  constructor({
    windowSec = 6,
    minGapMs = 100,
    prominenceDb = 3,
    scale = 1.43,
  }: SyllableCounterOptions = {}) {
    this.windowMs = windowSec * 1000;
    this.minGap = minGapMs;
    this.prominence = prominenceDb;
    this.scale = scale;
  }

  // 말소리 기준: 소음 바닥 + 12dB
  threshold(): number {
    return this.floor + 12;
  }

  // 20ms 장면 하나. db = 1kHz 둘레 소리 크기, t = 시각(ms)
  push(db: number, t: number): void {
    this.history.push(db);
    if (this.history.length > 500) this.history.shift();
    if (this.history.length % 25 === 0) {
      const sorted = [...this.history].sort((a, b) => a - b);
      this.floor = sorted[Math.floor(sorted.length * 0.1)] ?? this.floor;
    }
    const threshold = this.threshold();
    this.voicedFrames.push([t, db > threshold]);
    this.recent.push([t, db]);
    if (this.recent.length > 9) this.recent.shift();
    // 가운데 장면이 앞뒤 4장면 중 가장 크고, 앞쪽 가장 낮은 곳보다 prominence 넘게 높으면 봉우리
    const center = this.recent[4];
    if (this.recent.length === 9 && center !== undefined) {
      const [tc, dc] = center;
      const isMax = this.recent.every(([, d], i) => i === 4 || d <= dc);
      const minBefore = Math.min(...this.recent.slice(0, 4).map(([, d]) => d));
      if (
        isMax &&
        dc > threshold &&
        dc - minBefore >= this.prominence &&
        tc - this.lastPeak >= this.minGap
      ) {
        this.peaks.push(tc);
        this.lastPeak = tc;
      }
    }
    const cut = t - this.windowMs;
    while (this.peaks.length > 0 && (this.peaks[0] ?? 0) < cut) this.peaks.shift();
    while (this.voicedFrames.length > 0 && (this.voicedFrames[0]?.[0] ?? 0) < cut) {
      this.voicedFrames.shift();
    }
  }

  // 최근 창의 음절/분. 1초 넘는 침묵은 말한 시간에서 뺌. 말한 시간이 2초 미만이면 null
  spm(): number | null {
    let speak = 0;
    let silentRun = 0;
    for (const [, voiced] of this.voicedFrames) {
      if (voiced) {
        speak += FRAME_MS + (silentRun < 1000 ? silentRun : 0);
        silentRun = 0;
      } else {
        silentRun += FRAME_MS;
      }
    }
    if (speak < 2000) return null;
    return (this.peaks.length * this.scale) / (speak / 60000);
  }

  isVoiced(): boolean {
    return this.voicedFrames.at(-1)?.[1] ?? false;
  }
}
