import { describe, expect, it } from 'vitest';
import { pcm16ToFloat32, resampleToPcm16, StreamResampler } from './pcm';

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

describe('StreamResampler', () => {
  it('덩어리로 나눠 넣어도 통째로 바꾼 것과 길이·값이 같음 (반올림이 쌓이지 않음)', () => {
    const whole = sine(48000, 3);
    const expected = new Int16Array(resampleToPcm16(whole, 48000));
    const resampler = new StreamResampler(48000);
    const parts: number[] = [];
    for (let at = 0; at < whole.length; at += 2048) {
      parts.push(...resampler.push(whole.subarray(at, at + 2048)));
    }
    expect(parts.length).toBe(expected.length);
    expect(
      Math.max(...parts.map((value, i) => Math.abs(value - (expected[i] ?? 0)))),
    ).toBeLessThanOrEqual(1);
  });

  it('44.1kHz처럼 나누어떨어지지 않는 샘플레이트도 길이가 맞음', () => {
    const resampler = new StreamResampler(44100);
    let count = 0;
    for (let i = 0; i < 100; i += 1) count += resampler.push(new Float32Array(441)).length;
    expect(count).toBe(16000);
  });
});

describe('pcm16ToFloat32', () => {
  it('PCM16을 -1~1로, 끝의 홀수 바이트는 버림', () => {
    const bytes = new Uint8Array([0x00, 0x40, 0x00, 0xc0, 0x7f]);
    expect(Array.from(pcm16ToFloat32(bytes))).toEqual([0.5, -0.5]);
  });
});
