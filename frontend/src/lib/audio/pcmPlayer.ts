// src/lib/audio/pcmPlayer.ts — 서버가 조각으로 보내는 목소리(PCM16)를 끊기지 않게 이어서 틂
// 받은 조각을 앞 조각이 끝나는 때에 맞춰 예약함. 언제 다 끝나는지(whenDrained)를 알려 줌
import { pcm16ToFloat32 } from './pcm';

const START_DELAY_SEC = 0.05; // 첫 조각을 받자마자 틀면 앞이 잘릴 수 있어 조금 늦게 시작
const DRAIN_MARGIN_MS = 50; // 다 틀었다고 볼 때 남겨 두는 여유

export interface SpeechPose {
  open: number;
  round: number;
  wide: number;
}

export const REST_POSE: SpeechPose = { open: 0, round: 0, wide: 0 };

function clampUnit(value: number) {
  return Math.max(0, Math.min(1, value));
}

export class PcmPlayer {
  private readonly context: AudioContext;
  private readonly rate: number;
  private endAt = 0; // 예약한 마지막 조각이 끝나는 AudioContext 시각(초)
  private leftover: Uint8Array | null = null; // 조각이 홀수 바이트로 끊겨 남은 1바이트
  private sources = new Set<AudioBufferSourceNode>();
  private readonly analyser: AnalyserNode;
  private readonly wave: Float32Array<ArrayBuffer>;
  private readonly spectrum: Float32Array<ArrayBuffer>;

  constructor(context: AudioContext, rate: number) {
    this.context = context;
    this.rate = rate;
    this.analyser = context.createAnalyser();
    // 출력 장치의 샘플레이트가 달라도 약 21ms의 목소리를 분석한다.
    this.analyser.fftSize = 2 ** Math.round(Math.log2(context.sampleRate * 0.021));
    this.analyser.smoothingTimeConstant = 0.15;
    this.wave = new Float32Array(this.analyser.fftSize);
    this.spectrum = new Float32Array(this.analyser.frequencyBinCount);
    this.analyser.connect(context.destination);
  }

  // 받은 조각을 예약함 (rate Hz · 모노 · PCM16 little-endian)
  enqueue(data: ArrayBuffer): void {
    let bytes = new Uint8Array(data);
    if (this.leftover !== null) {
      const joined = new Uint8Array(this.leftover.length + bytes.length);
      joined.set(this.leftover);
      joined.set(bytes, this.leftover.length);
      bytes = joined;
      this.leftover = null;
    }
    if (bytes.length % 2 === 1) {
      this.leftover = bytes.slice(bytes.length - 1);
      bytes = bytes.subarray(0, bytes.length - 1);
    }
    const samples = pcm16ToFloat32(bytes);
    if (samples.length === 0) return;
    const buffer = this.context.createBuffer(1, samples.length, this.rate);
    buffer.getChannelData(0).set(samples);
    const source = this.context.createBufferSource();
    source.buffer = buffer;
    source.connect(this.analyser);
    const startAt = Math.max(this.context.currentTime + START_DELAY_SEC, this.endAt);
    source.start(startAt);
    this.endAt = startAt + buffer.duration;
    this.sources.add(source);
    source.onended = () => this.sources.delete(source);
  }

  // 화면을 그릴 때 스피커에서 실제로 재생 중인 질문 음성을 읽는다.
  readSpeechPose(): SpeechPose {
    if (this.context.state !== 'running' || this.context.currentTime >= this.endAt)
      return REST_POSE;
    this.analyser.getFloatTimeDomainData(this.wave);
    let energy = 0;
    for (const sample of this.wave) energy += sample * sample;
    const rms = Math.sqrt(energy / this.wave.length);
    if (rms < 0.006) return REST_POSE;

    this.analyser.getFloatFrequencyData(this.spectrum);
    const binHz = this.context.sampleRate / this.analyser.fftSize;
    let bass = 0;
    let mid = 0;
    let treble = 0;
    let firstPower = 0;
    let firstMoment = 0;
    let secondPower = 0;
    let secondMoment = 0;
    const lastBin = Math.min(this.spectrum.length, Math.ceil(3500 / binHz));
    for (let bin = Math.ceil(60 / binHz); bin < lastBin; bin++) {
      const hz = bin * binHz;
      const power = 10 ** (this.spectrum[bin] / 10);
      if (hz < 500) bass += power;
      else if (hz < 1600) mid += power;
      else treble += power;
      // 고주파로 갈수록 작아지는 에너지를 보정해 모음의 첫 두 공명 주파수를 추정한다.
      const weight = hz * power;
      if (hz >= 280 && hz < 1000) {
        firstPower += weight;
        firstMoment += hz * weight;
      }
      if (hz >= 950 && hz < 2900) {
        secondPower += weight;
        secondMoment += hz * weight;
      }
    }
    const first = firstMoment / (firstPower || 1);
    const second = secondMoment / (secondPower || 1);
    // ㅁ은 모음만큼 커도 입술이 닫혀 중·고음이 약해진다. 두 대역을 함께 봐서 ㅜ·ㅣ와 구별한다.
    const relativeDb = (power: number) => 10 * Math.log10((power + 1e-16) / (bass + 1e-16));
    const oral = clampUnit(Math.max((relativeDb(mid) + 25) / 11, (relativeDb(treble) + 37) / 13));
    const level = clampUnit((Math.log10(rms) + 2.2) / 1.15);
    const lipShape = oral * clampUnit((735 - first) / 210);
    return {
      open: level * oral * (0.33 + 0.67 * clampUnit((first - 345) / 385)),
      round: lipShape * clampUnit((1780 - second) / 500),
      wide: lipShape * clampUnit((second - 1900) / 590),
    };
  }

  // 지금까지 받은 조각을 다 틀면 풀림 (틀 것이 없으면 바로)
  whenDrained(): Promise<void> {
    return new Promise((resolve) => {
      const wait = () => {
        const leftMs = (this.endAt - this.context.currentTime) * 1000;
        if (leftMs <= 0) resolve();
        else setTimeout(wait, leftMs + DRAIN_MARGIN_MS);
      };
      wait();
    });
  }

  // 예약한 것을 모두 멈춤
  stop(): void {
    this.sources.forEach((source) => {
      source.onended = null;
      source.stop();
    });
    this.sources.clear();
    this.endAt = 0;
    this.leftover = null;
  }
}
