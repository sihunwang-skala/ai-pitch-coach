// src/lib/audio/pcmPlayer.ts — 서버가 조각으로 보내는 목소리(PCM16)를 끊기지 않게 이어서 틂
// 받은 조각을 앞 조각이 끝나는 때에 맞춰 예약함. 언제 다 끝나는지(whenDrained)를 알려 줌
import { pcm16ToFloat32 } from './pcm';

const START_DELAY_SEC = 0.05; // 첫 조각을 받자마자 틀면 앞이 잘릴 수 있어 조금 늦게 시작
const DRAIN_MARGIN_MS = 50; // 다 틀었다고 볼 때 남겨 두는 여유

export class PcmPlayer {
  private readonly context: AudioContext;
  private readonly rate: number;
  private endAt = 0; // 예약한 마지막 조각이 끝나는 AudioContext 시각(초)
  private leftover: Uint8Array | null = null; // 조각이 홀수 바이트로 끊겨 남은 1바이트
  private sources = new Set<AudioBufferSourceNode>();

  constructor(context: AudioContext, rate: number) {
    this.context = context;
    this.rate = rate;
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
    source.connect(this.context.destination);
    const startAt = Math.max(this.context.currentTime + START_DELAY_SEC, this.endAt);
    source.start(startAt);
    this.endAt = startAt + buffer.duration;
    this.sources.add(source);
    source.onended = () => this.sources.delete(source);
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
