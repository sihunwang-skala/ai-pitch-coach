import { describe, expect, it } from 'vitest';
import { getSaveText, shouldSave } from './scriptSlides';

describe('getSaveText', () => {
  it('쓰는 중이거나 저장 중이면 임시 저장 중', () => {
    expect(getSaveText(false, false, true)).toBe('임시 저장 중');
    expect(getSaveText(true, false, false)).toBe('임시 저장 중');
  });

  it('저장이 끝나고 쓴 글이 저장된 글과 같으면 자동 저장됨', () => {
    expect(getSaveText(false, false, false)).toBe('자동 저장됨');
  });

  it('실패하면 쓰는 중이어도 저장 못 함 — 다음 저장이 가면 다시 임시 저장 중', () => {
    expect(getSaveText(false, true, true)).toBe('저장 못 함');
    expect(getSaveText(true, true, true)).toBe('임시 저장 중');
  });
});

describe('shouldSave', () => {
  it('저장된 글과 다르면 보냄', () => {
    expect(shouldSave('새 글', '옛 글', null)).toBe(true);
  });

  it('저장된 글과 같으면 보내지 않음', () => {
    expect(shouldSave('같은 글', '같은 글', null)).toBe(false);
  });

  it('바로 전에 보낸 글과 같으면 보내지 않음 (저장이 아직 가는 중)', () => {
    expect(shouldSave('보낸 글', '옛 글', '보낸 글')).toBe(false);
  });

  it('보낸 뒤 더 썼으면 다시 보냄', () => {
    expect(shouldSave('보낸 글 더', '옛 글', '보낸 글')).toBe(true);
  });
});
