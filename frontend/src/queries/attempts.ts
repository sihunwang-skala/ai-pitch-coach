// src/queries/attempts.ts — 회차 조회 훅
import { useQuery } from '@tanstack/react-query';
import { getAttempts } from '@/api/attempts';
import { queryKeys } from '@/api/queryKeys';

// 제안의 회차 목록 (회차 번호순) — 리포트의 회차 선택, 홈의 회차별 그래프
// 회차를 만들거나 지우거나 분석이 끝나면 queryKeys.attempts(proposalId)를 무효화해서 다시 받기
export function useAttemptsQuery(proposalId: number) {
  return useQuery({
    queryKey: queryKeys.attempts(proposalId),
    queryFn: () => getAttempts(proposalId),
  });
}
