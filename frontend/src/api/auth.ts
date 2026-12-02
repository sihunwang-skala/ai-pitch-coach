// src/api/auth.ts — 로그인·회원가입 API 함수. 로그인 유지는 서버가 주는 HttpOnly 쿠키로 함
import { api } from '@/api/client';
import type { AuthUser, LoginRequest, SignupRequest, SocialProvider } from '@/types/api';
import { mockGetMe, mockLogin, mockLogout, mockSignup, mockSocialCallbackUrl } from '@/mocks/auth';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

// 간편 로그인 시작 주소 - GET /api/auth/oauth2/authorization/{provider}
// 브라우저가 이 주소로 이동하면 서버가 구글·카카오·네이버 로그인 창으로 보내고,
// 끝나면 서버가 쿠키를 심은 뒤 /auth/callback(실패면 /login?error=oauth)으로 돌려보냄.
// 처음 온 사람은 서버가 그 자리에서 계정을 만듦(= 간편 회원가입)
export function socialLoginUrl(provider: SocialProvider): string {
  if (USE_MOCK) return mockSocialCallbackUrl(provider);
  return `${BASE_URL}/api/auth/oauth2/authorization/${provider}`;
}

// 지금 로그인한 사용자 - GET /api/auth/me (로그인 안 했으면 401)
// provider는 가짜 데이터에서만 씀 (간편 로그인으로 돌아왔을 때 어떤 계정인지)
export function getMe(provider?: SocialProvider): Promise<AuthUser> {
  if (USE_MOCK) return mockGetMe(provider);
  return api<AuthUser>('/api/auth/me');
}

// 이메일로 가입 - POST /api/auth/signup (성공하면 바로 로그인된 상태)
export function signup(body: SignupRequest): Promise<AuthUser> {
  if (USE_MOCK) return mockSignup(body);
  return api<AuthUser>('/api/auth/signup', { method: 'POST', body: JSON.stringify(body) });
}

// 이메일로 로그인 - POST /api/auth/login (틀리면 401)
export function login(body: LoginRequest): Promise<AuthUser> {
  if (USE_MOCK) return mockLogin(body);
  return api<AuthUser>('/api/auth/login', { method: 'POST', body: JSON.stringify(body) });
}

// 로그아웃 - POST /api/auth/logout (쿠키 지움, 204)
export function logout(): Promise<void> {
  if (USE_MOCK) return mockLogout();
  return api<void>('/api/auth/logout', { method: 'POST' });
}
