// src/lib/queryClient.ts — 앱 전체에서 하나만 쓰는 QueryClient와 기본 옵션
import { QueryClient } from '@tanstack/react-query';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1, // 기본 3번 → 디버깅 헷갈려서 1번으로
      refetchOnWindowFocus: false, // 창 돌아올 때 자동 재요청 끔
    },
  },
});
