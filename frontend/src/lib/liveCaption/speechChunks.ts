// src/lib/liveCaption/speechChunks.ts — 녹화 중 마이크 소리를 받아쓰기 조각(15~30초)으로 나눔
// 엔진 화면 코드(ai/analysis-engine/web/js/gestures.js SpeechChunks)를 규칙 그대로 옮김 — 바꿀 땐 엔진 쪽과 같이
//  - 쉬어도 minSec(15초) 전에는 닫지 않고, 0.7초 쉬면 닫음. 계속 말하면 maxSec(30초)에서 자름 (엔진 구현기록 54)
//  - 닫을 때 끝 overlap(2.5초)을 다음 조각 앞에 다시 붙임. 겹친 곳은 엔진이 뒤 조각 단어를 씀 (구현기록 56)
//  - 말소리 기준: 최근 10초 소리 크기의 20% 지점(소음 바닥) × 3, 0.002~0.012. 처음 3초는 0.002 (구현기록 55)
import { resampleToPcm16 } from '@/lib/audio/pcm';

export interface SpeechChunk {
  start: number; // 녹화 시작부터 조각이 시작한 초
  end: number;
  pcm: ArrayBuffer; // 16kHz 모노 PCM16
}

interface Block {
  samples: Float32Array;
  start: number;
  end: number;
}

interface SpeechChunksOptions {
  rate: number; // 들어오는 소리의 샘플레이트 (AudioContext.sampleRate)
  onChunk: (chunk: SpeechChunk) => void;
  minSec?: number;
  maxSec?: number;
  overlap?: number;
}

const MAX_THRESHOLD = 0.012;
const MIN_THRESHOLD = 0.002;
const PAUSE_SEC = 0.7; // 이만큼 쉬면 조각을 닫을 수 있음
const GAP_SEC = 0.3; // 덩어리 사이가 이보다 벌어지면(소리가 끊김) 지금 조각을 닫음
const MIN_VOICED_SEC = 0.15; // 말소리가 이보다 적은 조각은 보내지 않음

export class SpeechChunks {
  private readonly rate: number;
  private readonly onChunk: (chunk: SpeechChunk) => void;
  private readonly minSec: number;
  private readonly maxSec: number;
  private readonly overlap: number;
  private threshold = MAX_THRESHOLD;
  private pre: Block[] = []; // 말이 시작되기 전 덩어리 (말 앞부분이 잘리지 않게 조금 붙임)
  private parts: Block[] = []; // 지금 조각의 덩어리
  private active = false;
  private lastVoice = 0;
  private voiced = 0;
  private lastEnd = 0;
  private preSeconds = 0.25;
  private history: number[] = []; // 최근 10초 덩어리들의 소리 크기

  constructor({ rate, onChunk, minSec = 15, maxSec = 30, overlap = 2.5 }: SpeechChunksOptions) {
    this.rate = rate;
    this.onChunk = onChunk;
    this.minSec = minSec;
    this.maxSec = maxSec;
    this.overlap = overlap;
  }

  // 덩어리 하나를 넣음. start = 녹화 시작부터 이 덩어리가 시작한 초
  push(samples: Float32Array, start: number): void {
    const end = start + samples.length / this.rate;
    let power = 0;
    for (const sample of samples) power += sample * sample;
    const rms = Math.sqrt(power / samples.length);

    this.history.push(rms);
    if (this.history.length > Math.round((10 * this.rate) / samples.length)) this.history.shift();
    const sorted = [...this.history].sort((a, b) => a - b);
    const floor = sorted[Math.floor(0.2 * (sorted.length - 1))] ?? 0;
    // 처음 3초는 소음 바닥을 알 수 없어 가장 낮은 기준으로 — 바로 말을 시작해도 앞부분이 빠지지 않게(침묵은 서버가 거름)
    const warm = this.history.length * samples.length < 3 * this.rate;
    this.threshold = warm
      ? MIN_THRESHOLD
      : Math.min(MAX_THRESHOLD, Math.max(MIN_THRESHOLD, floor * 3));
    const voice = rms >= this.threshold;

    if (this.lastEnd > 0 && start - this.lastEnd > GAP_SEC) {
      this.flush();
      this.pre = [];
    }
    this.lastEnd = end;
    const block: Block = { samples, start, end };

    if (!this.active) {
      this.pre.push(block);
      while (this.pre.length > 1 && start - (this.pre[0]?.end ?? start) > this.preSeconds) {
        this.pre.shift();
      }
      if (!voice) return;
      this.parts = this.pre;
      this.pre = [];
      this.active = true;
      this.voiced = 0;
      this.preSeconds = 0.25;
    } else {
      this.parts.push(block);
    }
    if (voice) {
      this.lastVoice = end;
      this.voiced += samples.length / this.rate;
    }

    const first = this.parts[0]?.start ?? start;
    if (end - this.lastVoice >= PAUSE_SEC && end - first >= this.minSec) {
      const tail =
        this.overlap > 0 ? this.parts.filter((part) => part.end >= end - this.overlap) : [];
      this.flush();
      // 멈춤이 3초 더 이어져도 앞 조각 끝이 남게 (긴 멈춤 앞 단어를 다음 조각이 문맥과 함께 다시 받아 적도록)
      if (tail.length > 0) {
        this.pre = tail;
        this.preSeconds = this.overlap + 3;
      }
    } else if (end - first >= this.maxSec) {
      const keep = Math.max(0.5, this.overlap);
      const tail = this.parts.filter((part) => part.end >= end - keep);
      this.flush();
      this.pre = tail;
      this.preSeconds = keep;
    }
  }

  // 지금 조각을 닫아 내보냄 (녹화 끝에도 부름)
  flush(): void {
    const first = this.parts[0];
    const last = this.parts.at(-1);
    if (this.active && this.voiced >= MIN_VOICED_SEC && first !== undefined && last !== undefined) {
      const samples = new Float32Array(Math.round((last.end - first.start) * this.rate));
      for (const part of this.parts) {
        const at = Math.max(0, Math.round((part.start - first.start) * this.rate));
        samples.set(part.samples.subarray(0, Math.max(0, samples.length - at)), at);
      }
      this.onChunk({ start: first.start, end: last.end, pcm: resampleToPcm16(samples, this.rate) });
    }
    this.parts = [];
    this.active = false;
    this.voiced = 0;
  }
}
