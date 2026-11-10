// src/queries/compare.ts — 회차 비교 조회 훅
import { useQuery } from '@tanstack/react-query';
import { getCompare } from '@/api/compare';
import { queryKeys } from '@/api/queryKeys';

interface UseCompareQueryOptions {
  enabled?: boolean; // false면 요청하지 않음
}

// presentationId가 null(주소가 잘못됨)이면 요청하지 않음
export function useCompareQuery(
  presentationId: number | null,
  { enabled = true }: UseCompareQueryOptions = {},
) {
  return useQuery({
    queryKey: queryKeys.compare(presentationId),
    queryFn: () => {
      if (presentationId === null) throw new Error('presentationId가 없어요');
      return getCompare(presentationId);
    },
    enabled: enabled && presentationId !== null,
  });
}
