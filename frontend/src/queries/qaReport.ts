// src/queries/qaReport.ts — 질의응답 리포트 조회 · 다음 연습 질문 고르기 (백엔드 #193)
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getQaReport, getQaReportHistory, getSavedQaReport, nextQaRound } from '@/api/qa';
import { queryKeys } from '@/api/queryKeys';
import type { QaComingBack, QaNextRoundRequest, QaReportResponse } from '@/types/api';

// 채점 중(GRADING)이면 이 간격으로 다시 받음 — Q&A 서버 안내 1~2초 (채점은 보통 4~9초)
export const QA_GRADING_POLL_MS = 1500;

// 마지막 연습의 리포트 (받기 전에는 data가 undefined). 탭을 열 때마다 새로 받음 (연습을 막 끝내고 왔을 수 있어서)
// enabled: 리포트 틀(RehearsalLayout)은 질의응답 리포트 탭일 때만 받음 (같은 캐시를 화면과 나눠 씀)
export function useQaReportQuery(
  proposalId: number,
  { enabled = true }: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: queryKeys.qaReport(proposalId),
    queryFn: () => getQaReport(proposalId),
    enabled,
    refetchInterval: (query) =>
      query.state.data?.status === 'GRADING' ? QA_GRADING_POLL_MS : false,
  });
}

// 저장해 둔 연습 목록 (리포트 탭의 연습 고르기). 마지막 연습이 바뀌면(새 연습을 끝냄) 다시 받음
export function useQaReportHistoryQuery(
  proposalId: number,
  latestPractice: number | null,
  { enabled = true }: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: queryKeys.qaReportHistory(proposalId, latestPractice),
    queryFn: () => getQaReportHistory(proposalId),
    enabled,
  });
}

// 고른 지난 연습의 리포트. 저장해 둔 것이라 다시 받을 일 없음 (reportId가 null이면 안 받음)
export function useSavedQaReportQuery(proposalId: number, reportId: number | null) {
  return useQuery({
    queryKey: queryKeys.qaSavedReport(proposalId, reportId ?? 0),
    queryFn: () => getSavedQaReport(proposalId, reportId ?? 0),
    enabled: reportId !== null,
    staleTime: Infinity,
  });
}

// 받은 '다음에 나오는 질문'을 캐시의 리포트에 넣음 (리포트 전체를 다시 받지 않아도 화면이 바뀜)
export function withComingBack(
  current: QaReportResponse | undefined,
  comingBack: QaComingBack,
): QaReportResponse | undefined {
  if (current?.report == null) return current;
  return { ...current, report: { ...current.report, comingBack } };
}

// 리포트의 + 버튼: 다음 연습에 질문 넣기·빼기
export function useNextQaRoundMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: QaNextRoundRequest) => nextQaRound(proposalId, body),
    onSuccess: (comingBack) => {
      queryClient.setQueryData<QaReportResponse>(queryKeys.qaReport(proposalId), (current) =>
        withComingBack(current, comingBack),
      );
    },
  });
}
