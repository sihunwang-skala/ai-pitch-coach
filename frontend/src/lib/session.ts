// src/lib/session.ts — 로그인 상태 보관 (브라우저 저장소)
// 두 가지 로그인이 있음
//  - mock: 미리 넣어 둔 계정 5개 (src/mocks/user.ts). 서버 없이 이 브라우저에서만 로그인
//  - server: 이메일 가입·간편 로그인(구글·카카오·네이버). 진짜 로그인 유지는 서버 쿠키가 하고, 여기엔 화면에 보일 이름·이메일만 둠
import { login, logout } from '@/api/auth';
import { ApiError } from '@/api/client';
import { MOCK_ACCOUNTS } from '@/mocks/user';
import type { AuthUser } from '@/types/api';

const STORAGE_KEY = 'captainq.session';
const listeners = new Set<() => void>();

export type StoredSession = { kind: 'mock'; email: string } | { kind: 'server'; user: AuthUser };

function notify() {
  listeners.forEach((listener) => listener());
}

function isAuthUser(value: unknown): value is AuthUser {
  if (typeof value !== 'object' || value === null) return false;
  return (
    'userId' in value &&
    typeof value.userId === 'number' &&
    'name' in value &&
    typeof value.name === 'string' &&
    'email' in value &&
    typeof value.email === 'string' &&
    'provider' in value &&
    typeof value.provider === 'string'
  );
}

// 저장해 둔 글자를 로그인 상태로 읽음. 예전 형식(이메일만 저장)도 계정 5개 로그인으로 읽음
export function parseSession(raw: string | null): StoredSession | null {
  if (raw === null || raw === '') return null;
  if (!raw.startsWith('{')) return { kind: 'mock', email: raw };
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== 'object' || value === null || !('kind' in value)) return null;
    if (value.kind === 'mock' && 'email' in value && typeof value.email === 'string') {
      return { kind: 'mock', email: value.email };
    }
    if (value.kind === 'server' && 'user' in value && isAuthUser(value.user)) {
      return { kind: 'server', user: value.user };
    }
    return null;
  } catch {
    return null;
  }
}

// 저장소를 못 쓰는 환경(사생활 보호 창 등)에서는 로그인 안 한 것으로 봄
// useSyncExternalStore가 같은 값인지 비교할 수 있게 글자 그대로 돌려줌 (읽는 쪽에서 parseSession)
export function getSessionRaw(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function subscribeSession(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener('storage', listener); // 다른 탭에서 로그인·로그아웃했을 때
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', listener);
  };
}

function save(session: StoredSession): boolean {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    return false;
  }
  notify();
  return true;
}

// 서버 로그인(이메일 가입·간편 로그인)이 끝나면 부름
export function saveServerSession(user: AuthUser): boolean {
  return save({ kind: 'server', user });
}

export type SignInResult = 'ok' | 'wrong';

// 이메일·비밀번호 로그인. 계정 5개 중 하나면 서버 없이 바로 들어가고, 아니면 서버에 물어봄
// 비밀번호가 틀리면 'wrong', 서버가 안 되는 등 다른 실패는 ApiError를 그대로 던짐
export async function signIn(email: string, password: string): Promise<SignInResult> {
  const account = MOCK_ACCOUNTS.find(
    (item) => item.email === email.trim() && item.password === password,
  );
  if (account !== undefined) {
    return save({ kind: 'mock', email: account.email }) ? 'ok' : 'wrong';
  }
  try {
    const user = await login({ email: email.trim(), password });
    return saveServerSession(user) ? 'ok' : 'wrong';
  } catch (error) {
    if (error instanceof ApiError && (error.status === 400 || error.status === 401)) return 'wrong';
    throw error;
  }
}

export function signOut() {
  const session = parseSession(getSessionRaw());
  if (session?.kind === 'server') {
    logout().catch(() => {
      // 쿠키를 못 지워도 이 화면에서는 로그아웃 처리 (다음 요청에서 서버가 다시 확인)
    });
  }
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // 저장소를 못 쓰면 지울 것도 없음
  }
  notify();
}
