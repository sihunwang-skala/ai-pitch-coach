// src/lib/session.ts — 로그인 상태 보관 (브라우저 저장소). 백엔드 로그인이 생기면 이 파일 안만 바꿈
import { MOCK_ACCOUNTS } from '@/mocks/user';

const STORAGE_KEY = 'captainq.session';
const listeners = new Set<() => void>();

function notify() {
  listeners.forEach((listener) => listener());
}

// 저장소를 못 쓰는 환경(사생활 보호 창 등)에서는 로그인 안 한 것으로 봄
export function getSessionEmail(): string | null {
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

// 맞는 계정이면 로그인하고 true, 아니면 false
export function signIn(email: string, password: string): boolean {
  const account = MOCK_ACCOUNTS.find(
    (item) => item.email === email.trim() && item.password === password,
  );
  if (account === undefined) return false;
  try {
    window.localStorage.setItem(STORAGE_KEY, account.email);
  } catch {
    return false;
  }
  notify();
  return true;
}

export function signOut() {
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // 저장소를 못 쓰면 지울 것도 없음
  }
  notify();
}
