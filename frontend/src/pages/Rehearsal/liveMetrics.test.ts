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
    expect(m.volume).toMatchObject({ value: -25, tone: 'good', status: '좋아요' });
    expect(m.filler).toMatchObject({ value: 0, tone: 'good', status: '없어요' });
    expect(m.silence).toMatchObject({ value: 0, tone: 'good', status: '없어요' });
  });

  it('빠르거나 시선이 자주 벗어나거나 목소리가 평소보다 8dB 넘게 작으면 warn', () => {
    const audio = { ...AUDIO, spm: 380, db: -34, longSilences: 3 };
    const m = byKey(buildLiveMetrics({ audio, gazeShare: 0.3, recordedSec: 60 }));
    expect(m.speed).toMatchObject({ tone: 'warn', status: '조금 빨라요' });
    expect(m.gaze).toMatchObject({ value: 30, tone: 'warn', status: '자주 벗어나요' });
    expect(m.volume).toMatchObject({ tone: 'warn', status: '작아졌어요' });
    expect(m.silence).toMatchObject({ value: 3, tone: 'warn' });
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
    expect(m.volume).toMatchObject({ value: -25, tone: 'neutral', status: '재는 중' });
  });
});
