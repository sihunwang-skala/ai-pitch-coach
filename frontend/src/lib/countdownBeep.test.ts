// 카운트다운 소리 — 숫자마다 짧게, 마지막 1초는 높고 길게, 녹화가 시작되는 0에서는 울리지 않음
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  beepFor,
  createCountdownBeeper,
  SILENCE_TIMEOUT_MS,
  startAfterSilence,
} from './countdownBeep';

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

// ── '바로 시작'·'취소' 때 울리던 소리 끄기 (#420 지원 님: 녹화가 켜질 때 소리가 63ms, 고친 뒤에도 줄이는 5ms가 남아 있었음) ──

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
  isSounding = false; // 지금 소리가 나는지 (시험에서 녹화 시작 순간의 신호를 봄)
  start() {
    this.isSounding = true;
  }
  stop(at: number) {
    this.stops.push(at);
  }
  // 소리 장치가 멈춤 시각에 이르러 소리를 끝냄
  finish() {
    this.isSounding = false;
    this.onended?.();
  }
}

class FakeGain extends FakeNode {
  gain = new FakeParam();
}

class FakeAudioContext {
  static last: FakeAudioContext | null = null;
  currentTime = 10;
  outputLatency = 0;
  baseLatency = 0;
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
    void beeper.silence();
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
    context.oscillators[0].finish(); // 끝남
    void beeper.silence();
    expect(context.oscillators[0].stops).toHaveLength(1);
  });

  it('소리를 낼 수 없는 브라우저면 소리 없이', () => {
    vi.stubGlobal('AudioContext', undefined);
    expect(createCountdownBeeper()).toBeNull();
  });
});

// ── '바로 시작'은 안내음이 스피커까지 다 나간 뒤에 녹화를 켬 (#420 지원 님 재리뷰 둘) ──
// 소리 장치 시각(currentTime)과 타이머를 같이 흘려 봄

describe('바로 시작 — 녹화를 켜는 때', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('AudioContext', FakeAudioContext);
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  // 소리 장치 시각과 타이머를 1ms씩 함께 흘림 (실제처럼 기다리는 동안 소리 장치 시각도 흐름)
  async function advance(context: FakeAudioContext, ms: number) {
    for (let done = 0; done < ms; done += 1) {
      const step = Math.min(1, ms - done);
      context.currentTime += step / 1000;
      await vi.advanceTimersByTimeAsync(step);
    }
  }

  function setup(outputLatency = 0, baseLatency = 0) {
    const beeper = createCountdownBeeper()!;
    const context = FakeAudioContext.last!;
    context.outputLatency = outputLatency;
    context.baseLatency = baseLatency;
    const soundingAtStart: number[] = [];
    // 녹화를 켜는 순간 소리 나는 오실레이터 수를 적어 둠
    const recordStart = () =>
      vi.fn(() => {
        soundingAtStart.push(context.oscillators.filter((node) => node.isSounding).length);
      });
    return { beeper, context, soundingAtStart, recordStart };
  }

  it('멈춤 알림 전에는 켜지 않고, 켜는 순간 안내음 신호가 0', async () => {
    const { beeper, context, soundingAtStart, recordStart } = setup();
    beeper.play(beepFor(1)!); // 10초 ~ 10.25초
    await advance(context, 100); // 울리는 도중
    const start = recordStart();
    void startAfterSilence(beeper, start, () => false);
    await advance(context, 100);
    expect(start).not.toHaveBeenCalled(); // 아직 멈춤 알림이 없음
    context.oscillators[0].finish();
    await advance(context, 1);
    expect(start).toHaveBeenCalledTimes(1);
    expect(soundingAtStart).toEqual([0]);
  });

  it('줄여 끈 뒤 스피커 출력 지연만큼 더 기다림', async () => {
    const { beeper, context, recordStart } = setup(0.04);
    beeper.play(beepFor(2)!);
    await advance(context, 50);
    const start = recordStart();
    void startAfterSilence(beeper, start, () => false); // 10.055에 멈추고 10.095에 다 나감
    await advance(context, 5);
    context.oscillators[0].finish();
    await advance(context, 38);
    expect(start).not.toHaveBeenCalled();
    await advance(context, 3);
    expect(start).toHaveBeenCalledTimes(1);
  });

  it('방금 끝난 소리가 아직 스피커로 나가는 중이면 그만큼 기다림', async () => {
    // 지원 님 Chrome: 지연 29.3ms인데 ended 3.9ms 뒤에 녹화가 켜졌음
    const { beeper, context, recordStart } = setup(0.02, 0.0093);
    beeper.play(beepFor(2)!); // 10초 ~ 10.1초
    await advance(context, 100);
    context.oscillators[0].finish(); // 저절로 끝남 → 울리는 목록은 빔
    await advance(context, 3.9);
    const start = recordStart();
    void startAfterSilence(beeper, start, () => false); // 10.1293까지 기다려야 함
    await advance(context, 24);
    expect(start).not.toHaveBeenCalled();
    await advance(context, 3);
    expect(start).toHaveBeenCalledTimes(1);
  });

  it('기다리는 도중 다시 눌러도 같은 시각까지 기다림', async () => {
    // 지원 님 Chrome: 전체 지연 145.3ms 중 75.9ms만 지나 녹화가 켜졌음
    const { beeper, context, recordStart } = setup(0.14, 0.0053);
    beeper.play(beepFor(1)!);
    await advance(context, 100);
    let turn = 1;
    const first = recordStart();
    void startAfterSilence(beeper, first, () => turn !== 1); // 10.105에 멈추고 10.2503에 다 나감
    await advance(context, 5);
    context.oscillators[0].finish();
    await advance(context, 70.9);
    turn = 2; // 다시 누름 — 앞의 시작은 무름
    const second = recordStart();
    void startAfterSilence(beeper, second, () => turn !== 2);
    await advance(context, 73);
    expect(second).not.toHaveBeenCalled();
    await advance(context, 3);
    expect(second).toHaveBeenCalledTimes(1);
    expect(first).not.toHaveBeenCalled();
  });

  it('울리는 소리가 없으면 바로 켜고, 기다리는 사이 취소했으면 켜지 않음', async () => {
    const { beeper, context } = setup();
    const start = vi.fn();
    await startAfterSilence(beeper, start, () => false);
    expect(start).toHaveBeenCalledTimes(1);

    beeper.play(beepFor(3)!);
    let isCancelled = false;
    const later = vi.fn();
    void startAfterSilence(beeper, later, () => isCancelled);
    isCancelled = true; // 기다리는 사이 '취소'
    context.oscillators[0].finish();
    await advance(context, 50);
    expect(later).not.toHaveBeenCalled();
  });

  it('멈춤 알림이 오지 않아도(멈춘 소리 장치) 잠시 뒤에는 켬', async () => {
    const { beeper } = setup();
    beeper.play(beepFor(2)!);
    const start = vi.fn();
    void startAfterSilence(beeper, start, () => false);
    // 소리 장치 시각은 멈춘 채 타이머만 흐름
    await vi.advanceTimersByTimeAsync(SILENCE_TIMEOUT_MS);
    expect(start).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(10);
    expect(start).toHaveBeenCalledTimes(1);
  });
});
