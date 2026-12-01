// src/lib/qaPcm.test.ts — 질의응답 소리 숫자 변환 (마이크 줄이기 · PCM16 바꾸기 · 100ms씩 끊기 · 받은 조각 풀기)
import { describe, expect, it } from 'vitest';
import { ByteChunker, Downsampler, floatToPcm16, Pcm16Decoder } from './qaPcm';

describe('Downsampler', () => {
  it('48,000 → 16,000은 세 개씩 평균 내 하나로 만든다', () => {
    const output = new Downsampler(48000, 16000).push(
      new Float32Array([0.3, 0.6, 0.9, -0.3, -0.6, -0.9]),
    );
    expect(Array.from(output).map((value) => Number(value.toFixed(4)))).toEqual([0.6, -0.6]);
  });

  it('덩어리가 나뉘어 들어와도 한 번에 넣은 것과 같은 결과가 나온다', () => {
    const input = Float32Array.from({ length: 441 }, (_, index) => Math.sin(index / 7));
    const whole = new Downsampler(44100, 16000).push(input);
    const split = new Downsampler(44100, 16000);
    const parts = [
      split.push(input.subarray(0, 100)),
      split.push(input.subarray(100, 257)),
      split.push(input.subarray(257)),
    ];
    expect(parts.flatMap((part) => Array.from(part))).toEqual(Array.from(whole));
    // 441개(10ms) → 160개쯤. 마지막 하나는 소수 계산에 따라 다음 덩어리로 넘어갈 수 있음
    expect(whole.length).toBeGreaterThanOrEqual(159);
    expect(whole.length).toBeLessThanOrEqual(160);
  });

  it('이미 16,000이면 그대로 돌려준다', () => {
    const input = new Float32Array([0.1, 0.2]);
    expect(new Downsampler(16000, 16000).push(input)).toBe(input);
  });
});

describe('floatToPcm16', () => {
  it('little-endian 16비트로 바꾸고, 범위를 넘는 값은 끝 값으로 자른다', () => {
    const bytes = floatToPcm16(new Float32Array([0, 1, -1, 2, -2]));
    const view = new DataView(bytes.buffer);
    expect([0, 2, 4, 6, 8].map((offset) => view.getInt16(offset, true))).toEqual([
      0, 32767, -32767, 32767, -32767,
    ]);
  });
});

describe('ByteChunker', () => {
  it('정한 크기씩 끊고 남은 것은 flush로 꺼낸다', () => {
    const chunker = new ByteChunker(4);
    expect(chunker.push(new Uint8Array([1, 2, 3]))).toEqual([]);
    expect(chunker.push(new Uint8Array([4, 5, 6, 7, 8, 9]))).toEqual([
      new Uint8Array([1, 2, 3, 4]),
      new Uint8Array([5, 6, 7, 8]),
    ]);
    expect(chunker.flush()).toEqual(new Uint8Array([9]));
    expect(chunker.flush()).toBeNull();
  });

  it('clear하면 남은 것을 버린다', () => {
    const chunker = new ByteChunker(4);
    chunker.push(new Uint8Array([1, 2]));
    chunker.clear();
    expect(chunker.flush()).toBeNull();
  });
});

describe('Pcm16Decoder', () => {
  it('floatToPcm16으로 만든 것을 다시 풀면 거의 같은 값이 나온다', () => {
    const samples = new Float32Array([0, 0.5, -0.5, 0.25]);
    const decoded = new Pcm16Decoder().push(floatToPcm16(samples).buffer);
    Array.from(decoded).forEach((value, index) =>
      expect(value).toBeCloseTo(samples[index] ?? 0, 3),
    );
  });

  it('조각이 홀수 바이트에서 끊겨도 다음 조각과 이어서 푼다', () => {
    const bytes = floatToPcm16(new Float32Array([0.5, -0.25, 0.125]));
    const decoder = new Pcm16Decoder();
    const first = decoder.push(bytes.slice(0, 3).buffer); // 샘플 하나 반
    const second = decoder.push(bytes.slice(3).buffer);
    expect(first.length).toBe(1);
    expect(second.length).toBe(2);
    expect(second[0]).toBeCloseTo(-0.25, 3);
    expect(second[1]).toBeCloseTo(0.125, 3);
  });
});
