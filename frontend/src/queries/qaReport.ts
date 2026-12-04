// src/queries/qaReport.ts — 질의응답 리포트 조회 · 다음 연습 질문 고르기 (백엔드 #193)
import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getQaReport, getQaReportHistory, getSavedQaReport, nextQaRound } from '@/api/qa';
import { queryKeys } from '@/api/queryKeys';
import type { QaReportTarget } from '@/lib/qaReportTarget';
import type { QaComingBack, QaNextRoundRequest, QaReportResponse } from '@/types/api';

// 채점 중(GRADING)이면 이 간격으로 다시 받음 — Q&A 서버 안내 1~2초 (채점은 보통 4~9초)
export const QA_GRADING_POLL_MS = 1500;

// 제안 홈에서 질의응답 리포트를 받아 둘 때, 받은 결과를 다시 받지 않는 시간
const QA_SYNC_STALE_MS = 60_000;

function reportKey(proposalId: number, target?: QaReportTarget) {
  return target
    ? queryKeys.qaPracticeReport(proposalId, target.talkId, target.practice)
    : queryKeys.qaReport(proposalId);
}

// 마지막 연습의 리포트 (받기 전에는 data가 undefined). 탭을 열 때마다 새로 받음 (연습을 막 끝내고 왔을 수 있어서)
// enabled: 리포트 틀(RehearsalLayout)은 질의응답 리포트 탭일 때만 받음 (같은 캐시를 화면과 나눠 씀)
// staleTime: 받은 결과를 이만큼은 새로 받지 않음 (기본 0 — 탭을 열 때마다 새로). 홈에서 부를 때만 줌
export function useQaReportQuery(
  proposalId: number,
  {
    enabled = true,
    target,
    staleTime = 0,
  }: { enabled?: boolean; target?: QaReportTarget; staleTime?: number } = {},
) {
  return useQuery({
    queryKey: reportKey(proposalId, target),
    queryFn: () => getQaReport(proposalId, target),
    enabled,
    staleTime,
    refetchInterval: (query) =>
      query.state.data?.status === 'GRADING' ? QA_GRADING_POLL_MS : false,
  });
}

// 저장해 둔 연습 목록 (리포트 탭의 연습 고르기). 마지막 연습이 바뀌면(latestKey) 다시 받음
export function useQaReportHistoryQuery(
  proposalId: number,
  latestKey: string | null,
  { enabled = true }: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: queryKeys.qaReportHistory(proposalId, latestKey),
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

// 제안 홈: 질의응답을 끝내고 리포트 탭을 안 열었으면 서버에 리포트가 아직 저장되지 않아 ④가 '연습했어요'로 안 바뀜.
// 홈에서 리포트를 한 번 받아 두면 서버가 받으면서 저장함 → 다 만들어졌으면(READY) 홈 숫자를 다시 받음.
// 채점 중이면 useQaReportQuery가 알아서 다시 받음. 받을 게 없으면(NONE) 그대로 둠
// 리포트 틀(RehearsalLayout)도 같은 방법으로 '질의응답 리포트' 탭을 열지 정함 (#421 지원 님 — 첫 연습 뒤 리포트를 안 열어도 탭이 열리게)
// 돌려주는 값: noPractice = Q&A 서버에 연습이 없다고 방금 확인함(마지막 받기가 성공해서 NONE). 받는 중·모름·실패면 false
// (전에 받아 둔 NONE이 있어도 다시 받기가 실패하면 data는 NONE으로 남음 → isError도 봐야 함, #421 지원 님)
export function useQaReportSync(
  proposalId: number,
  needed: boolean,
  { staleTime = QA_SYNC_STALE_MS }: { staleTime?: number } = {},
) {
  const queryClient = useQueryClient();
  // 질의응답을 아직 안 한 제안은 홈을 열 때마다·창을 다시 볼 때마다 Q&A 서버를 부르게 됨 → 1분은 받은 결과(NONE)를 그대로 씀 (#247 인서 님)
  // 리포트 탭은 staleTime 0이라 탭을 열면 늘 새로 받음
  const { data, isFetching, isError } = useQaReportQuery(proposalId, {
    enabled: needed,
    staleTime,
  });
  const isReady = data?.status === 'READY';
  useEffect(() => {
    if (!needed || !isReady) return;
    void queryClient.invalidateQueries({ queryKey: queryKeys.proposalHome(proposalId) });
  }, [needed, isReady, proposalId, queryClient]);
  return { noPractice: needed && data?.status === 'NONE' && !isFetching && !isError };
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
