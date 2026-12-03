import { describe, expect, it } from 'vitest';
import { INSERTING_TEXT, REWRITING_TEXT, getInsertBlockReason } from './insertGuard';

describe('getInsertBlockReason', () => {
  it('고치는 중도 넣는 중도 아니면 막지 않음', () => {
    expect(getInsertBlockReason(false, false)).toBeNull();
  });

  it('AI로 고치는 중이면 막음', () => {
    expect(getInsertBlockReason(true, false)).toBe(REWRITING_TEXT);
  });

  it('다른 넣기가 가는 중이면 막음 — 코치 넣기와 키워드 넣기가 같은 장을 서로 덮지 않게', () => {
    expect(getInsertBlockReason(false, true)).toBe(INSERTING_TEXT);
  });

  it('둘 다면 고치는 중을 먼저 알림', () => {
    expect(getInsertBlockReason(true, true)).toBe(REWRITING_TEXT);
  });
});
