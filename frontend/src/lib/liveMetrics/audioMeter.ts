// src/lib/liveMetrics/audioMeter.ts — 녹화 중 마이크 소리로 실시간 지표(말 빠르기·목소리 크기·긴 침묵)를 잼
// 마이크 덩어리(약 43ms)를 받는 대로 20ms씩 잘라 봉우리 세기(SyllableCounter)에 넣음. 무거운 계산 없이 덩어리마다 한 번 훑음
// 시각은 '녹화한 시간' 기준 초 (일시정지 동안의 소리는 LiveCapture가 넣지 않음)
// 목소리 크기 규칙은 엔진 화면 코드(web/js/live.js AlertEngine)에서 옮겨 옴 — 그 파일은 12/2에 지워서 이 파일이 원본
import { Bandpass, FRAME_MS, rmsDb, SyllableCounter } from './syllableCounter';

const RECENT_DB_SEC = 4; // 목소리 크기 = 최근 4초 동안 말한 장면의 평균 (엔진 live.js voicedDb)
const MIN_RECENT_FRAMES = 80; // 최근 말한 장면이 이만큼(1.6초) 안 되면 크기를 안 냄 (엔진: 0.2초 × 8)
const BASELINE_FRAMES = 400; // 처음 말한 8초(20ms × 400)의 중앙값 = 이 사람의 평소 크기 (엔진: 0.2초 × 40)
// 말을 시작한 뒤 이만큼 넘게 쉬면 긴 침묵 한 번. 리포트의 '문장 사이 긴 침묵'과 같은 값 (rubric.json segments.long_silence_sec)
export const LONG_SILENCE_SEC = 3.5;
// '말함'은 말소리 장면이 0.25초 넘게 이어질 때만 (의자 소리·기침 같은 짧은 소리 뒤 쉼을 긴 침묵으로 세지 않게, 은주 님 #261)
// 음절 사이 0.15초까지 끊긴 것은 이어진 것으로 봄 [설계값]
const MIN_SPEECH_SEC = 0.25;
const SPEECH_GAP_SEC = 0.15;

export interface AudioMetrics {
  spm: number | null; // 말 빠르기 어림(음절/분). 최근 6초에 말한 시간이 2초 안 되면 null
  db: number | null; // 최근 말소리 크기(dBFS, 0이 가장 큼). 최근에 말을 안 했으면 null
  baselineDb: number | null; // 처음 말한 8초의 평소 크기. 아직 모자라면 null
  longSilences: number; // 긴 침묵 횟수
  hasSpoken: boolean; // 녹화 중 말(0.25초 넘게 이어진 말소리)이 한 번이라도 있었나
}

export class LiveAudioMeter {
  private readonly rate: number;
  private readonly frameSize: number;
  private readonly bandpass: Bandpass;
  private readonly counter = new SyllableCounter();
  private raw: number[] = []; // 20ms가 안 차서 남은 소리
  private band: number[] = [];
  private rawStart = 0; // 남은 소리가 시작한 초
  private voicedDb: [number, number][] = []; // 최근 말한 장면 [초, dB]
  private calib: number[] = [];
  private baselineDb: number | null = null;
  private lastSpeech: number | null = null; // 마지막으로 '말함'이었던 초
  private runStart: number | null = null; // 지금 이어지는 말소리가 시작한 초
  private lastVoicedFrame: number | null = null;
  private silenceCounted = false; // 지금 이어지는 침묵을 이미 셌나
  private longSilences = 0;

  constructor(rate: number) {
    this.rate = rate;
    this.frameSize = Math.round((rate * FRAME_MS) / 1000);
    this.bandpass = new Bandpass(rate);
  }

  // 덩어리 하나. start = 녹화 시작부터 이 덩어리가 시작한 초
  push(samples: Float32Array, start: number): void {
    const filtered = this.bandpass.run(samples);
    if (this.raw.length === 0) this.rawStart = start;
    for (let i = 0; i < samples.length; i += 1) {
      this.raw.push(samples[i] ?? 0);
      this.band.push(filtered[i] ?? 0);
      if (this.raw.length === this.frameSize) {
        this.onFrame(new Float32Array(this.raw), new Float32Array(this.band), this.rawStart);
        this.raw = [];
        this.band = [];
        this.rawStart = start + (i + 1) / this.rate;
      }
    }
  }

  private onFrame(raw: Float32Array, band: Float32Array, t: number): void {
    const end = t + FRAME_MS / 1000;
    this.counter.push(rmsDb(band), end * 1000);
    if (this.counter.isVoiced()) {
      const db = rmsDb(raw);
      const start = end - FRAME_MS / 1000;
      if (this.lastVoicedFrame === null || start - this.lastVoicedFrame > SPEECH_GAP_SEC) {
        this.runStart = start;
      }
      this.lastVoicedFrame = end;
      if (this.runStart !== null && end - this.runStart >= MIN_SPEECH_SEC) {
        this.lastSpeech = end;
        this.silenceCounted = false;
      }
      this.voicedDb.push([end, db]);
      if (this.baselineDb === null) {
        this.calib.push(db);
        if (this.calib.length >= BASELINE_FRAMES) this.baselineDb = median(this.calib);
      }
    } else if (
      this.lastSpeech !== null &&
      !this.silenceCounted &&
      end - this.lastSpeech > LONG_SILENCE_SEC
    ) {
      this.longSilences += 1;
      this.silenceCounted = true;
    }
    while (this.voicedDb.length > 0 && (this.voicedDb[0]?.[0] ?? 0) <= end - RECENT_DB_SEC) {
      this.voicedDb.shift();
    }
  }

  snapshot(): AudioMetrics {
    const spm = this.counter.spm();
    const db =
      this.voicedDb.length >= MIN_RECENT_FRAMES
        ? this.voicedDb.reduce((sum, [, d]) => sum + d, 0) / this.voicedDb.length
        : null;
    return {
      spm: spm === null ? null : Math.round(spm),
      db: db === null ? null : Math.round(db),
      baselineDb: this.baselineDb === null ? null : Math.round(this.baselineDb),
      longSilences: this.longSilences,
      hasSpoken: this.lastSpeech !== null,
    };
  }
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[sorted.length >> 1] ?? 0;
}
