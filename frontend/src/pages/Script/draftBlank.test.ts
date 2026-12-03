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

  it('AI가 숫자의 조건·뜻을 바꿨으면(SCRIPT_REWRITE_CHANGED_MEANING) 그 장만 건너뛰고 다음 장 계속, 문구는 서버 것 그대로 (W-F3)', async () => {
    const message =
      'AI 수정안이 숫자의 조건이나 뜻(예: 기준 → 달성, 이상 → 미만)을 바꿔서 쓰지 않았어요. 다시 시도해 주세요.';
    const s = steps({ 2: new ApiError(503, 'SCRIPT_REWRITE_CHANGED_MEANING', message) });
    const result = await runDraft([1, 2, 3], s);
    expect(result.written).toEqual([1, 3]);
    expect(result.failed).toEqual([{ slideNo: 2, message }]);
    expect(result.stopped).toBeNull();
    expect(s.draft).toHaveBeenCalledTimes(3);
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

describe('runDraft — 멈춤 (#306 승민 님)', () => {
  it('엔진 시간 초과(504)면 첫 장에서 멈춤', async () => {
    const s = steps({ 1: new ApiError(504, 'ENGINE_TIMEOUT', '분석 엔진이 응답하지 않아요') });
    const result = await runDraft([1, 2, 3], s);
    expect(result.stopped).toBe('분석 엔진이 응답하지 않아요');
    expect(result.failed).toEqual([]);
    expect(s.draft).toHaveBeenCalledTimes(1);
  });

  it('엔진 연결 실패·네트워크 오류도 멈춤', async () => {
    const unavailable = await runDraft(
      [1, 2],
      steps({ 1: new ApiError(502, 'ENGINE_UNAVAILABLE', '연결 안 됨') }),
    );
    expect(unavailable.stopped).toBe('연결 안 됨');
    const network = await runDraft([1, 2], steps({ 1: new TypeError('Failed to fetch') }));
    expect(network.stopped).toBe('Failed to fetch');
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
