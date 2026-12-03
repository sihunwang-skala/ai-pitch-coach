// lib/audio/countdownBeep.test.ts — 질의응답 시작 카운트다운 소리: 세는 동안은 같은 '띵', 시작은 더 높고 길게
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CountdownBeeper, getBeep, playBeep } from './countdownBeep';

function fakeContext() {
  const param = {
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
    stop: vi.fn(),
  };
  const context = {
    currentTime: 1,
    destination: {},
    createOscillator: () => oscillator,
    createGain: () => gain,
  } as unknown as BaseAudioContext;
  return { context, oscillator, gain };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('getBeep', () => {
  it('3·2·1은 같은 소리, 0(시작)은 더 높고 길게', () => {
    expect(getBeep(3)).toEqual(getBeep(1));
    expect(getBeep(0).hz).toBeGreaterThan(getBeep(1).hz);
    expect(getBeep(0).sec).toBeGreaterThan(getBeep(1).sec);
  });
});

describe('playBeep', () => {
  it('짧게 틀고 끝나면 연결을 끊는다', () => {
    const { context, oscillator, gain } = fakeContext();

    playBeep(context, 2);

    expect(oscillator.frequency.value).toBe(getBeep(2).hz);
    expect(oscillator.start).toHaveBeenCalledWith(1);
    expect(oscillator.stop).toHaveBeenCalledWith(1 + getBeep(2).sec);
    oscillator.onended?.();
    expect(oscillator.disconnect).toHaveBeenCalled();
    expect(gain.disconnect).toHaveBeenCalled();
  });
});

describe('CountdownBeeper', () => {
  it('AudioContext가 없는 브라우저에서도 오류 없이 넘어간다', () => {
    vi.stubGlobal('AudioContext', undefined);
    const beeper = new CountdownBeeper();

    expect(() => {
      beeper.beep(3);
      beeper.close();
    }).not.toThrow();
  });

  it('AudioContext를 만들다 막혀도 오류 없이 넘어간다', () => {
    vi.stubGlobal(
      'AudioContext',
      vi.fn(() => {
        throw new Error('blocked');
      }),
    );

    expect(() => new CountdownBeeper().beep(3)).not.toThrow();
  });
});
