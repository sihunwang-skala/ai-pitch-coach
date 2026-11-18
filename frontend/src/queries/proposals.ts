// src/queries/proposals.ts — 내 제안 목록 조회·새 제안 만들기 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { createProposal, getProposals } from '@/api/proposals';
import { queryKeys } from '@/api/queryKeys';

export function useProposalsQuery() {
  return useQuery({
    queryKey: queryKeys.proposals(),
    queryFn: getProposals,
  });
}

// 만든 뒤 내 제안 목록을 다시 받음
export function useCreateProposalMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createProposal,
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
    },
  });
}
