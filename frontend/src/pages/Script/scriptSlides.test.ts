import { describe, expect, it } from 'vitest';
import { getRewriteNotice } from './scriptSlides';

describe('getRewriteNotice — AI로 고친 글에 붙는 안내', () => {
  it('문제가 없으면 null', () => {
    expect(getRewriteNotice({ truncated: false, barelyShortened: false })).toBeNull();
  });

  it('잘렸으면 잘렸다고 (거의 안 줄었어도 잘림을 먼저)', () => {
    expect(getRewriteNotice({ truncated: true, barelyShortened: true })).toBe(
      '고친 글이 길어서 뒷부분이 잘렸어요. 끝부분을 확인해 주세요.',
    );
  });

  it('더 짧게가 거의 안 줄었으면 알려 줌', () => {
    expect(getRewriteNotice({ truncated: false, barelyShortened: true })).toBe(
      '거의 줄지 않았어요. 한 번 더 눌러 보거나 직접 줄여 주세요.',
    );
  });
});
