// src/lib/session.ts — 로그인 상태 보관 (브라우저 저장소)
// 로그인은 모두 서버가 함 (계정 5개 · 이메일 가입 · 간편 로그인(구글))
// 진짜 로그인 유지는 서버 쿠키가 하고, 여기엔 화면에 보일 이름·이메일만 둠
// 가짜 데이터 모드(VITE_USE_MOCK=true)에서는 api/auth.ts가 서버 대신 src/mocks/auth.ts로 대조함
import { getMe, login, logout } from '@/api/auth';
import { ApiError, setUnauthorizedHandler } from '@/api/client';
import { resetWatchedAnalyses } from '@/lib/analysisWatch';
import { resetQueryClient } from '@/lib/queryClient';
import type { AuthUser } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (api/auth.ts와 같은 규칙)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';
const STORAGE_KEY = 'captainq.session';
const listeners = new Set<() => void>();
let signedOutPath: string | null = null; // getSignedOutPath

export type StoredSession = { kind: 'server'; user: AuthUser };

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

// 저장해 둔 글자를 로그인 상태로 읽음
// 예전 형식(이메일만 저장, { kind: 'mock' })은 서버 쿠키가 없는 로그인이라 로그인 안 한 것으로 봄 → 한 번 다시 로그인
export function parseSession(raw: string | null): StoredSession | null {
  if (raw === null || raw === '' || !raw.startsWith('{')) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== 'object' || value === null || !('kind' in value)) return null;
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

// 다른 탭에서 로그인·로그아웃한 것도 알려 줌 (맨 아래 handleOtherTabChange가 캐시를 정리한 뒤 부름)
export function subscribeSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

// 계정이 바뀔 때 이전 사용자의 조회 결과를 버림
// 진행 중인 요청을 먼저 취소해서, 늦게 온 이전 사용자의 응답이 새 사용자 화면에 들어가지 않게 함
function resetUserData() {
  resetQueryClient();
  resetWatchedAnalyses();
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

// 이 브라우저의 로그인 상태와 조회 결과를 지움 (서버 쿠키는 건드리지 않음)
// nextPath: 지운 뒤 RequireAuth가 보낼 곳 (null = 로그인 화면)
function clearSession(nextPath: string | null = null) {
  signedOutPath = nextPath;
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // 저장소를 못 쓰면 지울 것도 없음
  }
  resetUserData();
  notify();
}

// 서버 로그인(이메일 가입·간편 로그인)이 끝나면 부름. 이전 사용자의 조회 결과는 먼저 버림
export function saveServerSession(user: AuthUser): boolean {
  resetUserData();
  return save({ kind: 'server', user });
}

// 계정 설정에서 이름을 바꾼 뒤: 같은 사람이면 화면에 보일 정보만 최신으로 (조회 결과는 그대로 둠)
// 그사이 다른 계정으로 바뀌었으면 덮지 않음
export function updateSessionUser(user: AuthUser): void {
  const stored = parseSession(getSessionRaw());
  if (stored === null || stored.user.userId !== user.userId) return;
  save({ kind: 'server', user });
}

// 서버에서 로그인이 이미 끝났을 때(회원 탈퇴 뒤, 계정 설정 요청이 401) 이 브라우저의 로그인과 조회 결과를 지움
// nextPath: 로그인이 지워진 뒤 RequireAuth가 보낼 곳 (회원 탈퇴 = 랜딩). 없으면 로그인 화면
export function forgetSession(nextPath?: string): void {
  clearSession(nextPath ?? null);
}

// 로그인이 지워진 뒤 RequireAuth가 보낼 곳. null이면 로그인 화면 (다른 이유로 로그인이 지워지면 다시 null)
export function getSignedOutPath(): string | null {
  return signedOutPath;
}

export type SignInResult = 'ok' | 'wrong';

// 이메일·비밀번호 로그인 - 계정 5개도 다른 이메일과 똑같이 서버에 물어봄 (POST /api/auth/login)
// 비밀번호가 틀리면 'wrong', 서버가 안 되는 등 다른 실패는 ApiError를 그대로 던짐
export async function signIn(email: string, password: string): Promise<SignInResult> {
  try {
    const user = await login({ email: email.trim(), password });
    return saveServerSession(user) ? 'ok' : 'wrong';
  } catch (error) {
    if (error instanceof ApiError && (error.status === 400 || error.status === 401)) return 'wrong';
    throw error;
  }
}

export type SignOutResult = 'ok' | 'failed';

// 로그아웃 - 서버가 쿠키를 지웠다(204)거나 이미 로그인이 끝났다(401)고 답해야 이 화면에서도 지움
// 통신이 끊기거나 서버 오류(5xx)면 쿠키가 살아 있을 수 있어서 그대로 두고 'failed' → 다시 누를 수 있게
export async function signOut(): Promise<SignOutResult> {
  if (parseSession(getSessionRaw()) !== null) {
    try {
      await logout();
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) return 'failed';
    }
  }
  clearSession();
  return 'ok';
}

// 앱을 열 때 한 번: 저장해 둔 로그인이 있으면 서버 쿠키가 아직 살아 있는지 물어봄 (GET /api/auth/me)
// 401이면 저장해 둔 로그인을 지움 → 쿠키가 만료된 뒤 새로 고쳐도 로그인 화면에 머묾
// 서버가 안 되는 등 다른 실패는 그대로 둠 (다음 요청에서 401이 오면 그때 지움)
export async function verifySession(): Promise<void> {
  if (USE_MOCK) return; // 가짜 데이터는 쿠키가 없어서 물어볼 곳이 없음
  const raw = getSessionRaw();
  if (parseSession(raw) === null) return;
  try {
    const user = await getMe();
    // 기다리는 사이에 로그인이 바뀌었으면(다시 로그인·로그아웃) 늦게 온 답으로 덮지 않음
    if (getSessionRaw() !== raw) return;
    const stored = parseSession(raw);
    if (stored === null) return;
    if (stored.user.userId !== user.userId) {
      // 쿠키의 주인이 저장해 둔 사용자와 다름 → 이전 사용자의 조회 결과를 버리고 서버 사용자로 맞춤
      saveServerSession(user);
    } else if (JSON.stringify(stored.user) !== JSON.stringify(user)) {
      save({ kind: 'server', user }); // 같은 사람이면 이름·이메일만 최신으로
    }
  } catch (error) {
    // 기다리는 사이에 다시 로그인했으면 새 로그인은 지우지 않음
    if (error instanceof ApiError && error.status === 401 && getSessionRaw() === raw) {
      clearSession();
    }
  }
}

// 로그인이 필요한 요청(/api/auth/* 말고)이 401이면 로그인이 끝난 것 → 이 화면의 로그인도 지움
// 로그인 상태가 비면 RequireAuth가 로그인 화면으로 보냄
// 요청을 보낼 때의 로그인 상태를 기억해 두고, 그사이 다른 계정으로 바뀌었으면 늦게 온 401은 무시함
setUnauthorizedHandler({
  capture: getSessionRaw,
  handle: (captured) => {
    if (getSessionRaw() === captured) clearSession();
  },
});

// 다른 탭에서 로그인 상태가 바뀌면(storage 이벤트) 이 탭도 따라감
// 사용자가 바뀌었거나 로그아웃했으면 진행 중인 조회를 취소하고 캐시를 비운 뒤 화면에 알림
// (key가 null이면 저장소를 통째로 비운 것)
export function handleOtherTabChange(event: Pick<StorageEvent, 'key' | 'oldValue' | 'newValue'>) {
  if (event.key !== null && event.key !== STORAGE_KEY) return;
  const before = parseSession(event.oldValue)?.user.userId ?? null;
  const after = parseSession(event.key === null ? null : event.newValue)?.user.userId ?? null;
  if (before !== after || after === null) resetUserData();
  notify();
}

if (typeof window !== 'undefined') {
  window.addEventListener('storage', handleOtherTabChange);
}
