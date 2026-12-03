import { describe, expect, it } from 'vitest';
import type { AttemptSummary } from '@/types/api';
import { isQaLocked } from './qaLock';

function attempt(status: AttemptSummary['status']): AttemptSummary {
  return { status } as AttemptSummary;
}

describe('isQaLocked', () => {
  it('리허설을 한 번도 안 했으면 잠김', () => {
    expect(isQaLocked([])).toBe(true);
    expect(isQaLocked([attempt('FAILED'), attempt('UPLOADING')])).toBe(true);
  });

  it('리포트를 만드는 중(분석 중)이면 열림 (12/3)', () => {
    expect(isQaLocked([attempt('ANALYZING')])).toBe(false);
  });

  it('분석이 끝난 회차가 있으면 열림, 목록을 아직 못 받았으면 잠그지 않음', () => {
    expect(isQaLocked([attempt('DONE')])).toBe(false);
    expect(isQaLocked(undefined)).toBe(false);
  });
});
