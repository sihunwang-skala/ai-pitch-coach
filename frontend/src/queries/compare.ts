// src/queries/compare.ts — 회차 비교 조회 훅
import { useQuery } from '@tanstack/react-query';
import { getCompare } from '@/api/compare';
import { queryKeys } from '@/api/queryKeys';

interface UseCompareQueryOptions {
  enabled?: boolean; // false면 요청하지 않음
}

// proposalId가 null(주소가 잘못됨)이면 요청하지 않음
export function useCompareQuery(
  proposalId: number | null,
  { enabled = true }: UseCompareQueryOptions = {},
) {
  return useQuery({
    queryKey: queryKeys.compare(proposalId),
    queryFn: () => {
      if (proposalId === null) throw new Error('proposalId가 없어요');
      return getCompare(proposalId);
    },
    enabled: enabled && proposalId !== null,
  });
}
