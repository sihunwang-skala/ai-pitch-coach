// src/queries/coachingPlans.ts — 문장별 사전 코칭 조회·선택 훅 (작업 명세 C9)
import { useMutation, useQueries, useQueryClient } from '@tanstack/react-query';
import { ApiError } from '@/api/client';
import { getCoachingPlan, saveCoachingPlan } from '@/api/coachingPlans';
import { queryKeys } from '@/api/queryKeys';
import type { CoachingPlanUpdateRequest } from '@/types/api';

// 여러 메시지의 사전 코칭을 한꺼번에 (지금 장에 들어간 메시지만 넘김 — 후보 만들기가 엔진을 불러서)
export function useCoachingPlansQuery(proposalId: number, messageIds: string[]) {
  return useQueries({
    queries: messageIds.map((messageId) => ({
      queryKey: queryKeys.coachingPlan(proposalId, messageId),
      queryFn: () => getCoachingPlan(proposalId, messageId),
    })),
  });
}

// 고르기·해제. 성공하면 서버가 준 값을 캐시에 바로 넣고, 409(판본 바뀜)면 새로 받아 다시 고르게 함
export function useSaveCoachingPlanMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ messageId, body }: { messageId: string; body: CoachingPlanUpdateRequest }) =>
      saveCoachingPlan(proposalId, messageId, body),
    onSuccess: (saved, { messageId }) => {
      queryClient.setQueryData(queryKeys.coachingPlan(proposalId, messageId), saved);
    },
    onError: (error, { messageId }) => {
      if (error instanceof ApiError && error.status === 409) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.coachingPlan(proposalId, messageId),
        });
      }
    },
  });
}
