import { describe, expect, it } from 'vitest';
import { SpeechChunks, type SpeechChunk } from './speechChunks';

const RATE = 16000;
const BLOCK = 1600; // 0.1초씩 넣음
const LOUD = 0.1; // 말소리 (기준 0.002~0.012보다 큼)
const QUIET = 0.0001;

// pattern: [소리 크기, 초] 차례로. 녹화 시작부터 이어지는 시각으로 넣음
function feed(pattern: [number, number][]): { chunks: SpeechChunk[]; chunker: SpeechChunks } {
  const chunks: SpeechChunk[] = [];
  const chunker = new SpeechChunks({ rate: RATE, onChunk: (chunk) => chunks.push(chunk) });
  let at = 0;
  for (const [level, sec] of pattern) {
    for (let i = 0; i < Math.round((sec * RATE) / BLOCK); i += 1) {
      chunker.push(new Float32Array(BLOCK).fill(level), at / RATE);
      at += BLOCK;
    }
  }
  return { chunks, chunker };
}

const round = (value: number) => Math.round(value * 10) / 10;

describe('SpeechChunks', () => {
  // 겹침은 '끝 2.5초에 닿는 덩어리'부터라 덩어리 하나(여기선 0.1초)만큼 더 겹침 — 엔진 화면과 같은 규칙
  it('쉬지 않고 말하면 30초에서 자르고, 끝 2.5초를 다음 조각 앞에 다시 붙임', () => {
    const { chunks, chunker } = feed([[LOUD, 70]]);
    chunker.flush();
    expect(chunks.map((c) => [round(c.start), round(c.end)])).toEqual([
      [0, 30],
      [27.4, 57.4],
      [54.8, 70],
    ]);
  });

  it('15초 전에는 쉬어도 닫지 않고, 15초가 지난 뒤 0.7초 쉬면 닫음', () => {
    const { chunks } = feed([
      [LOUD, 5],
      [QUIET, 1], // 15초 전 멈춤 → 그대로
      [LOUD, 12],
      [QUIET, 1], // 18초에 멈춤 → 닫음
    ]);
    expect(chunks).toHaveLength(1);
    expect(round(chunks[0]?.start ?? -1)).toBe(0);
    expect(round(chunks[0]?.end ?? -1)).toBe(18.7);
  });

  it('멈춘 뒤 다시 말하면 앞 조각 끝 2.5초를 붙여서 시작함 (긴 멈춤이어도)', () => {
    const { chunks, chunker } = feed([
      [LOUD, 18],
      [QUIET, 3],
      [LOUD, 5],
    ]);
    chunker.flush();
    expect(chunks.map((c) => [round(c.start), round(c.end)])).toEqual([
      [0, 18.7],
      [16.1, 26],
    ]);
  });

  it('말소리가 없으면 조각을 보내지 않음', () => {
    const { chunks, chunker } = feed([[QUIET, 40]]);
    chunker.flush();
    expect(chunks).toHaveLength(0);
  });

  it('녹화 끝(flush)에 남은 조각을 보냄. PCM 길이는 조각 길이 × 16kHz × 2바이트', () => {
    const { chunks, chunker } = feed([[LOUD, 4]]);
    expect(chunks).toHaveLength(0);
    chunker.flush();
    expect(chunks).toHaveLength(1);
    const chunk = chunks[0];
    expect(chunk?.pcm.byteLength).toBe(
      Math.round(((chunk?.end ?? 0) - (chunk?.start ?? 0)) * RATE) * 2,
    );
  });

  it('조각은 엔진 한도(0.2~34초) 안', () => {
    const { chunks, chunker } = feed([
      [LOUD, 33],
      [QUIET, 0.5],
      [LOUD, 40],
      [QUIET, 2],
      [LOUD, 0.5],
    ]);
    chunker.flush();
    for (const chunk of chunks) {
      expect(chunk.end - chunk.start).toBeGreaterThanOrEqual(0.2);
      expect(chunk.end - chunk.start).toBeLessThanOrEqual(34);
    }
  });
});
