// src/hooks/useCurrentUser.ts — 지금 로그인한 사용자. 로그인이 생기면 이 파일만 바꿈
import { MOCK_USER } from '@/mocks/user';

export interface CurrentUser {
  name: string;
  role: string;
  email: string;
}

// 로그인 전까지: 개발 서버(pnpm dev)에서만 예시 사용자를 보여 주고, 빌드 결과에는 넣지 않음
export function useCurrentUser(): CurrentUser | null {
  return import.meta.env.DEV ? MOCK_USER : null;
}
