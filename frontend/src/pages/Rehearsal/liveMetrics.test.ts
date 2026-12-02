import { describe, expect, it } from 'vitest';
import type { LiveAudioSnapshot } from '@/lib/liveCaption/liveCapture';
import { buildLiveMetrics, EMPTY_LIVE_METRICS } from './liveMetrics';

const AUDIO: LiveAudioSnapshot = {
  spm: 280,
  db: -25,
  baselineDb: -24,
  longSilences: 0,
  hasSpoken: true,
  fillers: 0,
};

function byKey(metrics: ReturnType<typeof buildLiveMetrics>) {
  return Object.fromEntries(metrics.map((m) => [m.key, m]));
}

describe('buildLiveMetrics', () => {
  it('녹화 전 카드는 다섯 줄 모두 측정 전', () => {
    expect(EMPTY_LIVE_METRICS.map((m) => [m.label, m.status, m.value])).toEqual([
      ['말 빠르기', '측정 전', null],
      ['시선', '측정 전', null],
      ['목소리 크기', '측정 전', null],
      ['채움말', '측정 전', null],
      ['긴 침묵', '측정 전', null],
    ]);
  });

  it('아직 잰 값이 없으면 재는 중', () => {
    const metrics = buildLiveMetrics({ audio: null, gazeShare: null, recordedSec: 2 });
    expect(metrics.every((m) => m.status === '재는 중' && m.value === null)).toBe(true);
  });

  it('알맞은 값이면 good 칩, 값·막대를 채움', () => {
    const m = byKey(buildLiveMetrics({ audio: AUDIO, gazeShare: 0.9, recordedSec: 60 }));
    expect(m.speed).toMatchObject({ value: 280, tone: 'good', status: '알맞아요' });
    expect(m.speed?.ratio).toBeCloseTo(280 / 450);
    expect(m.gaze).toMatchObject({ value: 90, tone: 'good', ratio: 0.9 });
    // 목소리 크기는 숫자(dBFS) 없이 평소 대비 칩과 막대만
    expect(m.volume).toMatchObject({ value: null, unit: null, tone: 'good', status: '그대로예요' });
    expect(m.volume?.ratio).toBeCloseTo(0.5 - 1 / 32);
    expect(m.filler).toMatchObject({ value: 0, tone: 'good', status: '없어요' });
    expect(m.silence).toMatchObject({ value: 0, tone: 'good', status: '없어요' });
  });

  it('빠르거나 시선이 자주 벗어나거나 목소리가 평소보다 8dB 넘게 작으면 warn', () => {
    const audio = { ...AUDIO, spm: 380, db: -34, longSilences: 3 };
    const m = byKey(buildLiveMetrics({ audio, gazeShare: 0.3, recordedSec: 60 }));
    expect(m.speed).toMatchObject({ tone: 'warn', status: '조금 빨라요' });
    expect(m.gaze).toMatchObject({ value: 30, tone: 'warn', status: '자주 벗어나요' });
    expect(m.volume).toMatchObject({ value: null, tone: 'warn', status: '작아졌어요' });
    expect(m.silence).toMatchObject({ value: 3, tone: 'warn' });
  });

  it('말 빠르기 260–350은 알맞아요 (리포트 기준표와 같음), 목소리가 평소보다 8dB 넘게 크면 커졌어요', () => {
    const at = (spm: number) =>
      byKey(buildLiveMetrics({ audio: { ...AUDIO, spm }, gazeShare: null, recordedSec: 60 })).speed;
    expect(at(340)).toMatchObject({ tone: 'good', status: '알맞아요' });
    expect(at(351)).toMatchObject({ tone: 'warn', status: '조금 빨라요' });
    expect(at(259)).toMatchObject({ tone: 'warn', status: '조금 느려요' });
    const loud = byKey(
      buildLiveMetrics({ audio: { ...AUDIO, db: -10 }, gazeShare: null, recordedSec: 60 }),
    ).volume;
    expect(loud).toMatchObject({ tone: 'neutral', status: '커졌어요' });
    expect(loud?.ratio).toBeCloseTo(0.5 + 14 / 32);
  });

  it('채움말은 분당 2회 넘으면 warn — 첫 1분은 1분으로 보고 나눔', () => {
    const at = (fillers: number, recordedSec: number) =>
      byKey(buildLiveMetrics({ audio: { ...AUDIO, fillers }, gazeShare: null, recordedSec }))
        .filler;
    expect(at(2, 20)).toMatchObject({ value: 2, tone: 'good' });
    expect(at(3, 20)).toMatchObject({ value: 3, tone: 'warn', status: '조금 많아요' });
    expect(at(3, 120)).toMatchObject({ tone: 'good' });
  });

  it('받아 적은 조각이 아직 없으면 채움말만 재는 중', () => {
    const m = byKey(
      buildLiveMetrics({ audio: { ...AUDIO, fillers: null }, gazeShare: 0.9, recordedSec: 10 }),
    );
    expect(m.filler).toMatchObject({ value: null, status: '재는 중' });
    expect(m.speed?.value).toBe(280);
  });

  it('평소 크기를 잡기 전에는 목소리 크기 칩이 재는 중', () => {
    const m = byKey(
      buildLiveMetrics({ audio: { ...AUDIO, baselineDb: null }, gazeShare: null, recordedSec: 5 }),
    );
    expect(m.volume).toMatchObject({ value: null, tone: 'neutral', status: '재는 중' });
  });
});
