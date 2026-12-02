// src/hooks/useCurrentUser.ts — 지금 로그인한 사용자. 로그인 방식이 바뀌어도 화면은 이 훅만 씀
import { useMemo, useSyncExternalStore } from 'react';
import { getSessionRaw, parseSession, subscribeSession } from '@/lib/session';

export interface CurrentUser {
  name: string;
  role: string;
  email: string;
}

const DEFAULT_ROLE = '발표자'; // 서버 계정은 역할 칸이 없어서 모두 같은 이름을 씀

// 로그인 안 했으면 null
export function useCurrentUser(): CurrentUser | null {
  const raw = useSyncExternalStore(subscribeSession, getSessionRaw);
  return useMemo(() => {
    const session = parseSession(raw);
    if (session === null) return null;
    return { name: session.user.name, role: DEFAULT_ROLE, email: session.user.email };
  }, [raw]);
}
