// src/hooks/useCurrentUser.ts — 지금 로그인한 사용자. 로그인 방식이 바뀌어도 화면은 이 훅만 씀
import { useMemo, useSyncExternalStore } from 'react';
import { getSessionRaw, parseSession, subscribeSession } from '@/lib/session';
import type { AuthProvider } from '@/types/api';

export interface CurrentUser {
  userId: number; // 사용자별로 브라우저에 저장하는 설정(알림 설정)의 열쇠
  name: string;
  role: string;
  email: string;
  provider: AuthProvider; // 이번에 로그인한 방법 — 계정 설정에서 비밀번호 칸을 보일지 정함
}

const DEFAULT_ROLE = '발표자'; // 서버 계정은 역할 칸이 없어서 모두 같은 이름을 씀

// 로그인 안 했으면 null
export function useCurrentUser(): CurrentUser | null {
  const raw = useSyncExternalStore(subscribeSession, getSessionRaw);
  return useMemo(() => {
    const session = parseSession(raw);
    if (session === null) return null;
    const { userId, name, email, provider } = session.user;
    return { userId, name, role: DEFAULT_ROLE, email, provider };
  }, [raw]);
}
