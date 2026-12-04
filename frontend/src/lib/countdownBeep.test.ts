// 카운트다운 소리 — 숫자마다 짧게, 마지막 1초는 높고 길게, 녹화가 시작되는 0에서는 울리지 않음
import { describe, expect, it } from 'vitest';
import { beepFor } from './countdownBeep';

describe('카운트다운 소리', () => {
  it('5·4·3·2는 같은 짧은 소리', () => {
    const ticks = [5, 4, 3, 2].map(beepFor);
    expect(new Set(ticks.map((tone) => tone?.frequency)).size).toBe(1);
    expect(ticks.every((tone) => tone !== null && tone.duration <= 0.15)).toBe(true);
  });

  it('1은 더 높고 긴 소리', () => {
    const tick = beepFor(2);
    const last = beepFor(1);
    expect(last).not.toBeNull();
    expect(last!.frequency).toBeGreaterThan(tick!.frequency);
    expect(last!.duration).toBeGreaterThan(tick!.duration);
    // 녹화가 시작되기 전에 끝남
    expect(last!.duration).toBeLessThan(1);
  });

  it('0(녹화 시작)에서는 울리지 않음', () => {
    expect(beepFor(0)).toBeNull();
  });
});
