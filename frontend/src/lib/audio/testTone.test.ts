// lib/audio/testTone.test.ts — 스피커 확인 소리가 0.5초 뒤 멈추고 연결을 정리하는지
import { describe, expect, it, vi } from 'vitest';
import { playTestTone } from './testTone';

describe('playTestTone', () => {
  it('기본 출력으로 0.5초 틀고, 끝나면 연결을 끊고 돌아온다', async () => {
    const param = {
      value: 0,
      setValueAtTime: vi.fn(),
      linearRampToValueAtTime: vi.fn(),
      exponentialRampToValueAtTime: vi.fn(),
    };
    const gain = { gain: param, connect: vi.fn(), disconnect: vi.fn() };
    const oscillator = {
      type: '',
      frequency: { value: 0 },
      onended: null as (() => void) | null,
      connect: vi.fn(() => gain),
      disconnect: vi.fn(),
      start: vi.fn(),
      stop: vi.fn(() => oscillator.onended?.()),
    };
    const destination = {};
    const context = {
      currentTime: 2,
      destination,
      createOscillator: () => oscillator,
      createGain: () => gain,
    } as unknown as BaseAudioContext;

    await playTestTone(context);

    expect(gain.connect).toHaveBeenCalledWith(destination);
    expect(oscillator.start).toHaveBeenCalledWith(2);
    expect(oscillator.stop).toHaveBeenCalledWith(2.5);
    expect(oscillator.disconnect).toHaveBeenCalled();
    expect(gain.disconnect).toHaveBeenCalled();
  });
});
