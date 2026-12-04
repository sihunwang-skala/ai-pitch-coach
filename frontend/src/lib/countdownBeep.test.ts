// 카운트다운 소리 — 숫자마다 짧게, 마지막 1초는 높고 길게, 녹화가 시작되는 0에서는 울리지 않음
import { afterEach, describe, expect, it, vi } from 'vitest';
import { beepFor, createCountdownBeeper } from './countdownBeep';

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

// ── '바로 시작'·'취소' 때 울리던 소리 끄기 (#420 지원 님: 녹화가 켜질 때 소리가 63ms 남아 있었음) ──

class FakeParam {
  value = 0;
  events: string[] = [];
  setValueAtTime(value: number, at: number) {
    this.value = value;
    this.events.push(`set ${value}@${at}`);
  }
  linearRampToValueAtTime(value: number, at: number) {
    this.events.push(`ramp ${value}@${at}`);
  }
  cancelScheduledValues(at: number) {
    this.events.push(`cancel@${at}`);
  }
}

class FakeNode {
  connect<T>(next: T): T {
    return next;
  }
}

class FakeOscillator extends FakeNode {
  type = 'sine';
  frequency = new FakeParam();
  stops: number[] = [];
  onended: (() => void) | null = null;
  start() {}
  stop(at: number) {
    this.stops.push(at);
  }
}

class FakeGain extends FakeNode {
  gain = new FakeParam();
}

class FakeAudioContext {
  static last: FakeAudioContext | null = null;
  currentTime = 10;
  state = 'running';
  destination = {};
  oscillators: FakeOscillator[] = [];
  gains: FakeGain[] = [];
  closed = false;
  constructor() {
    FakeAudioContext.last = this;
  }
  createOscillator() {
    const node = new FakeOscillator();
    this.oscillators.push(node);
    return node;
  }
  createGain() {
    const node = new FakeGain();
    this.gains.push(node);
    return node;
  }
  resume() {
    return Promise.resolve();
  }
  close() {
    this.closed = true;
    return Promise.resolve();
  }
}

describe('카운트다운 소리 끄기', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('울리는 중인 소리를 지금 시각에서 바로 멈춤', () => {
    vi.stubGlobal('AudioContext', FakeAudioContext);
    const beeper = createCountdownBeeper()!;
    const context = FakeAudioContext.last!;
    beeper.play(beepFor(1)!); // 10초에 시작해 10.25초에 끝날 소리
    context.currentTime = 10.1; // 울리는 도중 '바로 시작'
    beeper.silence();
    const [oscillator] = context.oscillators;
    // 원래 끝(10.25)보다 앞, 지금 시각 바로 뒤에 멈춤
    expect(Math.max(...oscillator.stops.slice(1))).toBeLessThan(10.11);
    expect(context.gains[0].gain.events).toContain('cancel@10.1');
    expect(context.gains[0].gain.events.at(-1)).toMatch(/^ramp 0@10\.10/);
  });

  it('이미 끝난 소리는 다시 건드리지 않음', () => {
    vi.stubGlobal('AudioContext', FakeAudioContext);
    const beeper = createCountdownBeeper()!;
    const context = FakeAudioContext.last!;
    beeper.play(beepFor(2)!);
    context.oscillators[0].onended?.(); // 끝남
    beeper.silence();
    expect(context.oscillators[0].stops).toHaveLength(1);
  });

  it('소리를 낼 수 없는 브라우저면 소리 없이', () => {
    vi.stubGlobal('AudioContext', undefined);
    expect(createCountdownBeeper()).toBeNull();
  });
});
