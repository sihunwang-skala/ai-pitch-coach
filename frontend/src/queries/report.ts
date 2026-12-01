// src/queries/report.ts — 발표 리포트 조회 훅
import { useQuery } from '@tanstack/react-query';
import { getReport } from '@/api/attempts';
import { ApiError } from '@/api/client';
import { queryKeys } from '@/api/queryKeys';

// 리포트가 아직 없다는 답(409 REPORT_NOT_READY, 업로드 중·분석 중) — 화면은 '리포트 만드는 중'을 보여 줌
export function isReportNotReady(error: unknown): boolean {
  return error instanceof ApiError && error.code === 'REPORT_NOT_READY';
}

// 주소가 잘못돼 id가 null이면 요청하지 않음 (화면은 바깥 틀이 '없는 화면'으로 처리)
export function useReportQuery(proposalId: number | null, attemptId: number | null) {
  return useQuery({
    queryKey: queryKeys.report(proposalId ?? 0, attemptId ?? 0),
    queryFn: () => {
      if (proposalId === null || attemptId === null) throw new Error('주소가 잘못됐어요');
      return getReport(proposalId, attemptId);
    },
    enabled: proposalId !== null && attemptId !== null,
    // 409(분석 중·분석 실패)는 다시 물어도 같은 답이라 바로 화면에 넘김 — 분석 중이면 '리포트 만드는 중'이 기다리지 않고 뜸
    // 끝나는 것은 리포트 만드는 중 화면이 회차 상태를 물어서 알아챔 (components/ReportLoading)
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status === 409) && failureCount < 1,
  });
}
