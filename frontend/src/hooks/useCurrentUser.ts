// src/hooks/useCurrentUser.ts — 지금 로그인한 사용자. 로그인 방식이 바뀌어도 화면은 이 훅만 씀
import { useSyncExternalStore } from 'react';
import { getSessionEmail, subscribeSession } from '@/lib/session';
import { MOCK_ACCOUNTS } from '@/mocks/user';

export interface CurrentUser {
  name: string;
  role: string;
  email: string;
}

// 로그인 안 했으면 null
export function useCurrentUser(): CurrentUser | null {
  const email = useSyncExternalStore(subscribeSession, getSessionEmail);
  const account = MOCK_ACCOUNTS.find((item) => item.email === email);
  if (account === undefined) return null;
  return { name: account.name, role: account.role, email: account.email };
}
