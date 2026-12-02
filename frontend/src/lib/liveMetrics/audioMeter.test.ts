import { describe, expect, it } from 'vitest';
import { LiveAudioMeter } from './audioMeter';
import { Bandpass, rmsDb, SyllableCounter } from './syllableCounter';

const RATE = 16000;
const BLOCK = 683; // 마이크 덩어리처럼 20ms(320샘플)로 나눠떨어지지 않는 크기

// 음절처럼 소리가 솟았다 줄었다 하는 소리: 1kHz 소리를 1초에 syllablesPerSec번 켰다 끔
function speech(sec: number, syllablesPerSec: number, amp = 0.3): Float32Array {
  const out = new Float32Array(Math.round(sec * RATE));
  for (let i = 0; i < out.length; i += 1) {
    const t = i / RATE;
    const envelope = Math.sin(Math.PI * syllablesPerSec * t) ** 2;
    out[i] = amp * envelope * Math.sin(2 * Math.PI * 1000 * t);
  }
  return out;
}

const silence = (sec: number) => new Float32Array(Math.round(sec * RATE)).fill(0.00001);

// 녹화 시작부터 이어지는 시각으로 덩어리씩 넣음 (같은 meter에 다시 넣으면 앞에서 멈춘 시각부터)
const fedSamples = new WeakMap<LiveAudioMeter, number>();
function feed(meter: LiveAudioMeter, parts: Float32Array[]): void {
  let at = fedSamples.get(meter) ?? 0;
  for (const part of parts) {
    for (let i = 0; i < part.length; i += BLOCK) {
      const block = part.subarray(i, Math.min(part.length, i + BLOCK));
      meter.push(block, at / RATE);
      at += block.length;
    }
  }
  fedSamples.set(meter, at);
}

describe('rmsDb', () => {
  it('크기 1인 소리는 0dB, 조용하면 아주 작음', () => {
    expect(rmsDb(new Float32Array(320).fill(1))).toBeCloseTo(0, 5);
    expect(rmsDb(new Float32Array(320))).toBeLessThan(-100);
  });
});

describe('Bandpass', () => {
  it('1kHz는 남기고 낮은 소리(50Hz)는 크게 줄임', () => {
    const tone = (hz: number) =>
      Float32Array.from({ length: RATE }, (_, i) => Math.sin((2 * Math.PI * hz * i) / RATE));
    const keep = rmsDb(new Bandpass(RATE).run(tone(1000)).subarray(RATE / 2));
    const cut = rmsDb(new Bandpass(RATE).run(tone(50)).subarray(RATE / 2));
    expect(keep - cut).toBeGreaterThan(20);
  });
});

describe('SyllableCounter', () => {
  it('말한 시간이 2초가 안 되면 null', () => {
    const counter = new SyllableCounter();
    for (let t = 0; t < 1000; t += 20) counter.push(-20, t);
    expect(counter.spm()).toBeNull();
  });
});

describe('LiveAudioMeter', () => {
  it('말소리가 없으면 말 빠르기·크기는 null, 긴 침묵도 세지 않음', () => {
    const meter = new LiveAudioMeter(RATE);
    feed(meter, [silence(8)]);
    expect(meter.snapshot()).toMatchObject({
      spm: null,
      db: null,
      longSilences: 0,
      hasSpoken: false,
    });
  });

  it('1초에 5음절 말하면 말 빠르기는 분당 수백 음절로 어림하고, 크기는 dBFS', () => {
    const meter = new LiveAudioMeter(RATE);
    feed(meter, [silence(3), speech(8, 5)]);
    const { spm, db, hasSpoken } = meter.snapshot();
    expect(hasSpoken).toBe(true);
    // 봉우리 5개/초 × 보정 1.43 × 60 ≈ 429 — 어림값이라 넓게 봄
    expect(spm).toBeGreaterThan(250);
    expect(spm).toBeLessThan(600);
    expect(db).toBeLessThan(0);
    expect(db).toBeGreaterThan(-30);
  });

  it('말을 시작한 뒤 3.5초 넘게 쉬면 한 번 셈 — 3초는 안 셈, 길게 쉬어도 한 번, 말을 다시 하고 또 쉬면 또 셈', () => {
    const meter = new LiveAudioMeter(RATE);
    feed(meter, [silence(3), speech(4, 5), silence(6), speech(3, 5), silence(3), speech(2, 5)]);
    expect(meter.snapshot().longSilences).toBe(1);
    feed(meter, [silence(4)]);
    expect(meter.snapshot().longSilences).toBe(2);
  });

  it('짧은 소리(0.1초, 의자 소리 같은 것) 뒤에 길게 쉬어도 긴 침묵으로 세지 않음', () => {
    const meter = new LiveAudioMeter(RATE);
    feed(meter, [silence(3), speech(0.1, 5), silence(5)]);
    expect(meter.snapshot()).toMatchObject({ longSilences: 0, hasSpoken: false });
  });

  it('처음 말한 8초로 평소 크기를 잡음 — 그 전에는 null', () => {
    const meter = new LiveAudioMeter(RATE);
    feed(meter, [silence(3), speech(3, 5)]);
    expect(meter.snapshot().baselineDb).toBeNull();
    feed(meter, [speech(20, 5)]);
    expect(meter.snapshot().baselineDb).not.toBeNull();
  });
});
