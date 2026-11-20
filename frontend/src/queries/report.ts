// src/queries/report.ts — 발표 리포트 조회 훅
import { useQuery } from '@tanstack/react-query';
import { getReport } from '@/api/attempts';
import { queryKeys } from '@/api/queryKeys';

// 주소가 잘못돼 id가 null이면 요청하지 않음 (화면은 바깥 틀이 '없는 화면'으로 처리)
export function useReportQuery(proposalId: number | null, attemptId: number | null) {
  return useQuery({
    queryKey: queryKeys.report(proposalId ?? 0, attemptId ?? 0),
    queryFn: () => {
      if (proposalId === null || attemptId === null) throw new Error('주소가 잘못됐어요');
      return getReport(proposalId, attemptId);
    },
    enabled: proposalId !== null && attemptId !== null,
  });
}
