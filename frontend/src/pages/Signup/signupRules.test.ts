// pages/Signup/signupRules.test.ts — 회원가입 칸 확인 규칙
import { describe, expect, it } from 'vitest';
import { canSubmitSignup, isValidEmail, isValidPassword } from './signupRules';

const FILLED = { name: '홍길동', email: 'name@company.com', password: 'captain12', agreed: true };

describe('isValidPassword', () => {
  it('8자 이상이고 영문과 숫자가 섞이면 통과한다', () => {
    expect(isValidPassword('abcd1234')).toBe(true);
  });

  it('8자보다 짧거나 영문·숫자 중 하나만 있으면 막는다', () => {
    expect(isValidPassword('abc123')).toBe(false);
    expect(isValidPassword('abcdefgh')).toBe(false);
    expect(isValidPassword('12345678')).toBe(false);
  });
});

describe('isValidEmail', () => {
  it('앞뒤 빈칸은 무시하고 @와 점이 있으면 통과한다', () => {
    expect(isValidEmail(' name@company.com ')).toBe(true);
    expect(isValidEmail('name@company')).toBe(false);
    expect(isValidEmail('name.company.com')).toBe(false);
  });
});

describe('canSubmitSignup', () => {
  it('이름·이메일·비밀번호가 맞고 약관에 동의하면 가입할 수 있다', () => {
    expect(canSubmitSignup(FILLED)).toBe(true);
  });

  it('하나라도 빠지면 가입할 수 없다', () => {
    expect(canSubmitSignup({ ...FILLED, name: '  ' })).toBe(false);
    expect(canSubmitSignup({ ...FILLED, email: 'name' })).toBe(false);
    expect(canSubmitSignup({ ...FILLED, password: 'short1' })).toBe(false);
    expect(canSubmitSignup({ ...FILLED, agreed: false })).toBe(false);
  });
});
