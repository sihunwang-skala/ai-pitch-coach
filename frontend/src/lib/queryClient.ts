// src/lib/queryClient.ts — 로그인 세션별 QueryClient와 기본 옵션
import { QueryClient } from '@tanstack/react-query';

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: 1,
        refetchOnWindowFocus: false,
      },
    },
  });
}

export let queryClient = createQueryClient();
let queryClientVersion = 0;

export function getQueryClientVersion() {
  return queryClientVersion;
}

export function resetQueryClient() {
  const previous = queryClient;
  queryClient = createQueryClient();
  queryClientVersion += 1;
  void previous.cancelQueries();
  previous.clear();
}
