// src/lib/session.test.ts — 저장해 둔 로그인 상태 읽기
import { describe, expect, it } from 'vitest';
import { parseSession } from './session';

describe('parseSession', () => {
  it('비어 있으면 로그인 안 한 것', () => {
    expect(parseSession(null)).toBeNull();
    expect(parseSession('')).toBeNull();
  });

  it('예전 형식(이메일만)은 계정 5개 로그인으로 읽는다', () => {
    expect(parseSession('user1@captainq.dev')).toEqual({
      kind: 'mock',
      email: 'user1@captainq.dev',
    });
  });

  it('서버 로그인은 사용자 정보까지 읽는다', () => {
    const user = { userId: 7, name: '구글 사용자', email: 'g@captainq.dev', provider: 'GOOGLE' };
    expect(parseSession(JSON.stringify({ kind: 'server', user }))).toEqual({
      kind: 'server',
      user,
    });
  });

  it('모양이 깨졌으면 로그인 안 한 것으로 본다', () => {
    expect(parseSession('{"kind":"server","user":{"name":"x"}}')).toBeNull();
    expect(parseSession('{not json')).toBeNull();
  });
});
