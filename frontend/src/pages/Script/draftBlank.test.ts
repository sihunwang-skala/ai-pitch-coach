import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import { MAX_DRAFT_SLIDES, describeDraft, runDraft } from './draftBlank';

function steps(fail: Record<number, Error>) {
  return {
    draft: vi.fn(async (slideNo: number) => {
      if (slideNo in fail) throw fail[slideNo];
      return `${slideNo}장 초안`;
    }),
    save: vi.fn(async () => undefined),
    onProgress: vi.fn(),
  };
}

describe('runDraft', () => {
  it('한 장이 실패해도 건너뛰고 끝까지 씀', async () => {
    const s = steps({
      2: new ApiError(503, 'SCRIPT_REWRITE_UNVERIFIED_NUMBER', 'AI가 자료에 없는 숫자를 넣어서'),
    });
    const result = await runDraft([1, 2, 3], s);
    expect(result.written).toEqual([1, 3]);
    expect(result.failed).toEqual([{ slideNo: 2, message: 'AI가 자료에 없는 숫자를 넣어서' }]);
    expect(result.stopped).toBeNull();
    expect(s.onProgress).toHaveBeenLastCalledWith(3, 3);
  });

  it('하루 한도에 걸리면 뒤 장은 부르지 않고 멈춤', async () => {
    const s = steps({
      2: new ApiError(429, 'SCRIPT_REWRITE_DAILY_LIMIT', '오늘 쓸 수 있는 횟수를 다 썼어요'),
    });
    const result = await runDraft([1, 2, 3], s);
    expect(result.written).toEqual([1]);
    expect(result.stopped).toBe('오늘 쓸 수 있는 횟수를 다 썼어요');
    expect(s.draft).toHaveBeenCalledTimes(2);
  });
});

describe('describeDraft', () => {
  it('다 썼으면 null', () => {
    expect(describeDraft({ written: [1, 2], failed: [], stopped: null }, 0)).toBeNull();
  });

  it('건너뛴 장과 남은 장을 알려 줌', () => {
    const text = describeDraft(
      { written: [1], failed: [{ slideNo: 4, message: '숫자 문제' }], stopped: null },
      3,
    );
    expect(text).toContain('4장은');
    expect(text).toContain(`${MAX_DRAFT_SLIDES}장까지`);
  });
});
