// 지우지 못한 회차 기억 — 다시 찍어도 남아 있다가 다음 올리기 때 먼저 지움
import { describe, expect, it } from 'vitest';
import { ApiError } from '@/api/client';
import { AnalysisStartError, RecordingUploadError } from '@/queries/attempts';
import {
  forgetPendingCleanup,
  getCleanupAfterSend,
  getPendingCleanup,
  setPendingCleanup,
} from './pendingCleanup';

describe('pendingCleanup', () => {
  it('제안마다 하나씩 기억하고, 같은 회차일 때만 잊음', () => {
    setPendingCleanup(1, 10);
    setPendingCleanup(2, 20);
    expect(getPendingCleanup(1)).toBe(10);
    expect(getPendingCleanup(2)).toBe(20);

    forgetPendingCleanup(1, 99); // 그사이 다른 회차로 바뀐 경우 — 그대로 둠
    expect(getPendingCleanup(1)).toBe(10);
    forgetPendingCleanup(1, 10);
    expect(getPendingCleanup(1)).toBeUndefined();

    setPendingCleanup(2, undefined);
    expect(getPendingCleanup(2)).toBeUndefined();
  });
});

describe('getCleanupAfterSend', () => {
  it('업로드가 끊겼는데 회차를 못 지웠으면 그 회차를 기억', () => {
    expect(getCleanupAfterSend(new RecordingUploadError(new Error('끊김'), 7))).toBe(7);
  });

  it('회차를 지웠거나 만들기 전에 끊겼으면 지울 것이 없음', () => {
    expect(getCleanupAfterSend(new RecordingUploadError(new Error('끊김')))).toBeUndefined();
  });

  it('성공했거나 다른 오류면 지울 것이 없음 (올리기는 넘겨준 회차부터 지우고 시작함)', () => {
    expect(getCleanupAfterSend(null)).toBeUndefined();
    expect(getCleanupAfterSend(new Error('하루 한도'))).toBeUndefined();
    expect(
      getCleanupAfterSend(
        new AnalysisStartError(new ApiError(503, 'ENGINE_BUSY', '잠시 뒤 다시'), {
          attemptId: 1,
          videoId: 2,
          timeline: new Blob(),
          checkUpload: false,
        }),
      ),
    ).toBeUndefined();
  });
});
