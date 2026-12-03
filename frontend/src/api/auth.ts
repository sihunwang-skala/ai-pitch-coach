// src/api/auth.ts — 로그인·회원가입 API 함수. 로그인 유지는 서버가 주는 HttpOnly 쿠키로 함
import { api } from '@/api/client';
import type {
  AuthUser,
  ChangePasswordRequest,
  LoginRequest,
  SignupRequest,
  SocialProvider,
  UpdateMeRequest,
  WithdrawRequest,
} from '@/types/api';
import {
  mockChangePassword,
  mockGetMe,
  mockLogin,
  mockLogout,
  mockSignup,
  mockSocialCallbackUrl,
  mockUpdateMe,
  mockWithdraw,
} from '@/mocks/auth';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

// 간편 로그인 시작 주소 - GET /api/auth/oauth2/authorization/{provider}
// 브라우저가 이 주소로 이동하면 서버가 구글 로그인 창으로 보내고,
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

// ── 계정 설정 (QA 피드백 16번) ── 401이면 로그인이 끝난 것(계정이 없어짐·쿠키 만료) → 부른 쪽이 로그인 상태를 지움

// 이름 바꾸기 - PATCH /api/auth/me (바뀐 사용자를 돌려줌)
export function updateMe(body: UpdateMeRequest): Promise<AuthUser> {
  if (USE_MOCK) return mockUpdateMe(body);
  return api<AuthUser>('/api/auth/me', { method: 'PATCH', body: JSON.stringify(body) });
}

// 비밀번호 바꾸기 - PUT /api/auth/me/password (204). 이메일로 가입한 계정만
export function changePassword(body: ChangePasswordRequest): Promise<void> {
  if (USE_MOCK) return mockChangePassword(body);
  return api<void>('/api/auth/me/password', { method: 'PUT', body: JSON.stringify(body) });
}

// 회원 탈퇴 - DELETE /api/auth/me (204, 서버가 쿠키도 지움). 내 제안과 딸린 자료가 모두 지워짐
export function withdraw(body: WithdrawRequest): Promise<void> {
  if (USE_MOCK) return mockWithdraw(body);
  return api<void>('/api/auth/me', { method: 'DELETE', body: JSON.stringify(body) });
}
