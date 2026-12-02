// 분석 실패 창의 단계 줄 규칙 — 어디서 멈췄는지(getFailedStage)와 단계마다의 모양(getFailedStepState)
import { describe, expect, it } from 'vitest';
import { getFailedStage, getFailedStepState, getStepState } from './analysisStage';

describe('getFailedStage', () => {
  it('분석 중에 본 마지막 단계에서 멈춘 것으로 봄', () => {
    expect(getFailedStage('MEASURING', 'ANALYSIS_FAILED')).toBe('MEASURING');
    expect(getFailedStage('REPORTING', null)).toBe('REPORTING');
  });

  it('본 단계가 없어도 영상 문제면 첫 단계(받아쓰기)에서 멈춤', () => {
    expect(getFailedStage(null, 'VIDEO_UNREADABLE')).toBe('TRANSCRIBING');
    expect(getFailedStage(null, 'VIDEO_TOO_LONG')).toBe('TRANSCRIBING');
    expect(getFailedStage(null, 'UPLOAD_INCOMPLETE')).toBe('TRANSCRIBING');
    expect(getFailedStage(null, 'VIDEO_URL_EXPIRED')).toBe('TRANSCRIBING');
  });

  it('기다리는 중(QUEUED)에 실패한 것은 단계를 본 것으로 치지 않음', () => {
    expect(getFailedStage('QUEUED', 'VIDEO_URL_EXPIRED')).toBe('TRANSCRIBING');
    expect(getFailedStage('QUEUED', 'ANALYSIS_FAILED')).toBeNull();
  });

  it('엔진 분석 중 실패인데 본 단계가 없으면 모름 → 단계 줄을 숨김', () => {
    expect(getFailedStage(null, 'ANALYSIS_FAILED')).toBeNull();
    expect(getFailedStage(null, null)).toBeNull();
  });
});

describe('getFailedStepState', () => {
  it('멈춘 단계 앞은 끝남, 멈춘 단계는 failed, 뒤는 아직', () => {
    expect([0, 1, 2].map((index) => getFailedStepState(index, 'MEASURING'))).toEqual([
      'done',
      'failed',
      'next',
    ]);
    expect([0, 1, 2].map((index) => getFailedStepState(index, 'TRANSCRIBING'))).toEqual([
      'failed',
      'next',
      'next',
    ]);
  });
});

describe('getStepState', () => {
  it('기다리는 중(QUEUED)이면 세 단계 모두 아직 (리포트 만드는 중 카드의 작은 단계 줄)', () => {
    expect([0, 1, 2].map((index) => getStepState(index, 'QUEUED'))).toEqual([
      'next',
      'next',
      'next',
    ]);
  });
});
