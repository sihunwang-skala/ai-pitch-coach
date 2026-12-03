// pages/Settings/accountRules.test.ts — 계정 설정 규칙 (이름 저장 · 비밀번호 바꾸기 · 탈퇴 버튼)
import { describe, expect, it } from 'vitest';
import {
  canChangePassword,
  canSaveName,
  canWithdraw,
  hasPassword,
  isConfirmMismatch,
  providerLabel,
} from './accountRules';

describe('로그인 방식', () => {
  it('이메일·구글을 한국어로 보이고, 이메일 계정만 비밀번호가 있다', () => {
    expect(providerLabel('EMAIL')).toBe('이메일');
    expect(providerLabel('GOOGLE')).toBe('구글');
    expect(hasPassword('EMAIL')).toBe(true);
    expect(hasPassword('GOOGLE')).toBe(false);
  });
});

describe('canSaveName', () => {
  it('비우지 않고 지금 이름과 다를 때만 저장할 수 있다 (앞뒤 빈칸은 무시)', () => {
    expect(canSaveName('홍길동', '김철수')).toBe(true);
    expect(canSaveName('홍길동', ' 홍길동 ')).toBe(false);
    expect(canSaveName('홍길동', '   ')).toBe(false);
  });

  it('50자를 넘으면 막는다 (가입과 같은 한도)', () => {
    expect(canSaveName('홍길동', '가'.repeat(50))).toBe(true);
    expect(canSaveName('홍길동', '가'.repeat(51))).toBe(false);
  });
});

describe('canChangePassword', () => {
  const FILLED = { current: 'old12345', next: 'new12345', confirm: 'new12345' };

  it('지금 비밀번호를 쓰고, 새 비밀번호가 가입 규칙에 맞고, 확인과 같으면 바꿀 수 있다', () => {
    expect(canChangePassword(FILLED)).toBe(true);
  });

  it('지금 비밀번호가 비었거나 새 비밀번호가 규칙에 안 맞거나 확인이 다르면 막는다', () => {
    expect(canChangePassword({ ...FILLED, current: '' })).toBe(false);
    expect(canChangePassword({ ...FILLED, next: 'abcdefgh', confirm: 'abcdefgh' })).toBe(false);
    expect(canChangePassword({ ...FILLED, next: 'abc123', confirm: 'abc123' })).toBe(false);
    expect(canChangePassword({ ...FILLED, confirm: 'new12346' })).toBe(false);
  });

  it('확인 칸을 아직 안 썼으면 다르다고 하지 않는다', () => {
    expect(isConfirmMismatch({ ...FILLED, confirm: '' })).toBe(false);
    expect(isConfirmMismatch({ ...FILLED, confirm: 'new1234' })).toBe(true);
    expect(isConfirmMismatch(FILLED)).toBe(false);
  });
});

describe('canWithdraw', () => {
  it('이메일 계정은 비밀번호를 넣어야, 구글 계정은 바로 탈퇴할 수 있다', () => {
    expect(canWithdraw('EMAIL', '')).toBe(false);
    expect(canWithdraw('EMAIL', 'abcd1234')).toBe(true);
    expect(canWithdraw('GOOGLE', '')).toBe(true);
  });
});
