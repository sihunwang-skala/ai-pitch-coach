// pages/Login/loginMessages.test.ts — 로그인 화면에 처음 보여 줄 실패 문구
import { describe, expect, it } from 'vitest';
import { initialLoginError, SOCIAL_ERROR_MESSAGE } from './loginMessages';

describe('initialLoginError', () => {
  it('간편 로그인 실패(?error=oauth)면 이메일 제공 미동의·이메일 가입 주소 안내를 같이 보여 준다', () => {
    expect(initialLoginError('oauth')).toBe(SOCIAL_ERROR_MESSAGE);
    expect(SOCIAL_ERROR_MESSAGE).toContain('이메일 제공에 동의하지 않았거나');
    expect(SOCIAL_ERROR_MESSAGE).toContain('이메일로 이미 가입한 주소');
  });

  it('다른 값이나 없으면 문구 없음', () => {
    expect(initialLoginError(null)).toBeNull();
    expect(initialLoginError('other')).toBeNull();
  });
});
