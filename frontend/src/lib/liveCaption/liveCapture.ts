// src/lib/liveCaption/liveCapture.ts — 녹화 중 마이크 소리 → 받아쓰기 조각 → 서버 (한 번의 녹화)
// 시각은 '녹화한 시간' 기준: 일시정지 동안의 소리는 버리고 이어 셈 → 녹화된 영상의 시각과 맞음
// (엔진은 이 시각으로 녹화 중 받아 적은 단어를 영상 분석에 다시 씀)
// 같은 소리로 실시간 지표(말 빠르기·목소리 크기·긴 침묵)도 재고, 조각 응답의 단어로 채움말을 셈 (#15)
import { startMicCapture } from '@/lib/audio/micCapture';
import { LiveAudioMeter, type AudioMetrics } from '@/lib/liveMetrics/audioMeter';
import { countFillers, spliceWords } from '@/lib/liveMetrics/words';
import type { LiveWord } from '@/types/api';
import {
  LiveCaptionSender,
  type LiveCaptionApi,
  type LiveCaptionSummary,
} from './liveCaptionSender';
import { SpeechChunks } from './speechChunks';

// 실시간 지표 카드에 쓰는 소리 쪽 값
export interface LiveAudioSnapshot extends AudioMetrics {
  fillers: number | null; // 채움말 횟수. 받아 적은 조각이 아직 없으면 null
  transcribedSec: number | null; // 받아 적은 마지막 조각이 끝난 초 — 채움말/분의 분모 (녹화 시간보다 15~30초 늦음)
}

export class LiveCapture {
  private readonly context: AudioContext;
  private readonly chunker: SpeechChunks;
  private readonly meter: LiveAudioMeter;
  private words: LiveWord[] = [];
  private wordsEnd: number | null = null; // 받아 적은 마지막 조각이 끝난 초 (처음이면 null)
  private readonly capturing: Promise<(() => void) | null>;
  private sender: LiveCaptionSender | null = null;
  private recording = false;
  private recordedFrames = 0; // 녹화 중에 받은 샘플 수 (일시정지 동안은 세지 않음)
  private closed = false;

  // 장치가 켜지면 바로 소리를 잡기 시작함 (녹화를 시작한 순간부터 빠지지 않게). 녹화 전 소리는 버림
  constructor(stream: MediaStream) {
    this.context = new AudioContext();
    this.meter = new LiveAudioMeter(this.context.sampleRate);
    this.chunker = new SpeechChunks({
      rate: this.context.sampleRate,
      onChunk: (chunk) => this.sender?.add(chunk),
    });
    this.capturing = startMicCapture(this.context, stream, (samples) =>
      this.onBlock(samples),
    ).catch(
      () => null, // 소리를 못 잡아도 녹화는 그대로 (받아쓰기만 없음)
    );
  }

  private onBlock(samples: Float32Array): void {
    if (!this.recording || this.closed) return;
    const start = this.recordedFrames / this.context.sampleRate;
    this.recordedFrames += samples.length;
    if (this.sender !== null) this.chunker.push(samples, start);
    this.meter.push(samples, start);
  }

  // 조각(start~end초) 응답으로 받은 단어를 이어 붙임 (조각은 차례로 보내서 응답도 차례로 옴)
  addWords(start: number, end: number, words: readonly LiveWord[]): void {
    this.words = spliceWords(this.words, words, start, this.wordsEnd);
    this.wordsEnd = Math.max(this.wordsEnd ?? 0, end);
  }

  // 지금까지 잰 값 (실시간 지표 카드가 2초마다 읽음)
  snapshot(): LiveAudioSnapshot {
    return {
      ...this.meter.snapshot(),
      fillers: this.wordsEnd === null ? null : countFillers(this.words),
      transcribedSec: this.wordsEnd,
    };
  }

  // 녹화 시작·이어서 하기(true), 일시정지(false). 처음 시작할 때 받아쓰기 세션을 엶
  setRecording(recording: boolean, api?: LiveCaptionApi): void {
    if (this.closed) return;
    if (recording && api && this.sender === null) this.sender = new LiveCaptionSender(api);
    if (recording) void this.context.resume();
    this.recording = recording;
  }

  // 녹화 끝: 마지막 조각까지 보내고(최대 30초 기다림) timeline에 넣을 값을 돌려줌. 녹화를 안 했으면 null
  async finish(): Promise<LiveCaptionSummary | null> {
    if (this.closed) return null;
    this.recording = false;
    this.chunker.flush();
    await this.close();
    return this.sender === null ? null : this.sender.finish();
  }

  // 화면을 떠남: 소리 잡기를 멈춤. 녹화 중이었으면 남은 조각을 뒤에서 보내고 끝을 알림
  abandon(): void {
    if (this.closed) return;
    this.recording = false;
    void this.close();
    void this.sender?.finish();
  }

  private async close(): Promise<void> {
    this.closed = true;
    const stop = await this.capturing;
    stop?.();
    await this.context.close().catch(() => undefined);
  }
}
