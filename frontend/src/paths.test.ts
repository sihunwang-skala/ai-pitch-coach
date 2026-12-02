// src/paths.test.ts — 회원가입 기능 플래그(VITE_SIGNUP_ENABLED)에 따른 '무료로 시작' 주소
import { afterEach, describe, expect, it, vi } from 'vitest';

// 모듈 맨 위에서 플래그를 읽어서, 환경을 바꾼 뒤 새로 불러옴
async function loadPaths(flag: string | undefined) {
  if (flag !== undefined) vi.stubEnv('VITE_SIGNUP_ENABLED', flag);
  vi.resetModules();
  return import('./paths');
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe('회원가입 플래그', () => {
  it('false면 회원가입을 닫고 무료로 시작은 로그인으로', async () => {
    const { paths, SIGNUP_ENABLED } = await loadPaths('false');
    expect(SIGNUP_ENABLED).toBe(false);
    expect(paths.start()).toBe('/login');
  });

  it('값을 안 넣으면(기본) 열림', async () => {
    vi.stubEnv('VITE_SIGNUP_ENABLED', '');
    const { paths, SIGNUP_ENABLED } = await loadPaths(undefined);
    expect(SIGNUP_ENABLED).toBe(true);
    expect(paths.start()).toBe('/signup');
  });

  it('true면 회원가입을 열고 무료로 시작은 회원가입으로', async () => {
    const { paths, SIGNUP_ENABLED } = await loadPaths('true');
    expect(SIGNUP_ENABLED).toBe(true);
    expect(paths.start()).toBe('/signup');
  });
});
