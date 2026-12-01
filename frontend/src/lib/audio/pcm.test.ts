import { describe, expect, it } from 'vitest';
import { ByteChunker, Downsampler, floatToPcm16, pcm16ToFloat32, resampleToPcm16 } from './pcm';

function sine(rate: number, sec: number): Float32Array {
  const out = new Float32Array(Math.round(rate * sec));
  for (let i = 0; i < out.length; i += 1) out[i] = 0.5 * Math.sin((2 * Math.PI * 220 * i) / rate);
  return out;
}

describe('resampleToPcm16', () => {
  it('48kHz 1초는 16kHz 16000샘플(32000바이트)', () => {
    expect(resampleToPcm16(sine(48000, 1), 48000).byteLength).toBe(32000);
  });

  it('-1~1을 넘는 값은 잘라서 PCM16 끝값으로', () => {
    const view = new DataView(resampleToPcm16(Float32Array.from([2, -2]), 16000));
    expect(view.getInt16(0, true)).toBe(32767);
    expect(view.getInt16(2, true)).toBe(-32768);
  });
});

describe('Downsampler', () => {
  it('48,000 → 16,000은 세 개씩 평균 내 하나로 만든다', () => {
    const output = new Downsampler(48000).push(new Float32Array([0.3, 0.6, 0.9, -0.3, -0.6, -0.9]));
    expect(Array.from(output).map((value) => Number(value.toFixed(4)))).toEqual([0.6, -0.6]);
  });

  it('덩어리가 나뉘어 들어와도 한 번에 넣은 것과 같은 결과가 나온다', () => {
    const input = Float32Array.from({ length: 441 }, (_, index) => Math.sin(index / 7));
    const whole = new Downsampler(44100).push(input);
    const split = new Downsampler(44100);
    const parts = [
      split.push(input.subarray(0, 100)),
      split.push(input.subarray(100, 257)),
      split.push(input.subarray(257)),
    ];
    expect(parts.flatMap((part) => Array.from(part))).toEqual(Array.from(whole));
  });

  it('44.1kHz처럼 나누어떨어지지 않아도 소리가 밀리지 않음 (10초를 넣어도 16만 개에서 1개 넘게 안 어긋남)', () => {
    const downsampler = new Downsampler(44100);
    let count = 0;
    for (let i = 0; i < 1000; i += 1) count += downsampler.push(new Float32Array(441)).length;
    expect(Math.abs(count - 160000)).toBeLessThanOrEqual(1);
  });

  it('이미 16,000이면 그대로 돌려준다', () => {
    const input = new Float32Array([0.1, 0.2]);
    expect(new Downsampler(16000).push(input)).toBe(input);
  });
});

describe('floatToPcm16', () => {
  it('little-endian 16비트로 바꾸고, 범위를 넘는 값은 끝 값으로 자른다', () => {
    const bytes = floatToPcm16(new Float32Array([0, 1, -1, 2, -2]));
    const view = new DataView(bytes.buffer);
    expect([0, 2, 4, 6, 8].map((offset) => view.getInt16(offset, true))).toEqual([
      0, 32767, -32768, 32767, -32768,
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

describe('pcm16ToFloat32', () => {
  it('PCM16을 -1~1로, 끝의 홀수 바이트는 버림', () => {
    const bytes = new Uint8Array([0x00, 0x40, 0x00, 0xc0, 0x7f]);
    expect(Array.from(pcm16ToFloat32(bytes))).toEqual([0.5, -0.5]);
  });

  it('floatToPcm16으로 만든 것을 다시 풀면 거의 같은 값이 나온다', () => {
    const samples = new Float32Array([0, 0.5, -0.5, 0.25]);
    const decoded = pcm16ToFloat32(floatToPcm16(samples));
    Array.from(decoded).forEach((value, index) =>
      expect(value).toBeCloseTo(samples[index] ?? 0, 3),
    );
  });
});
