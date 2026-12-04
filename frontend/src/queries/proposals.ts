// src/queries/proposals.ts — 제안 조회·만들기·고치기·삭제 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createProposal,
  deleteProposal,
  getProposal,
  getProposalHome,
  getProposals,
  updateProposal,
} from '@/api/proposals';
import { queryKeys } from '@/api/queryKeys';
import type { ProposalUpdateRequest } from '@/types/api';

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

// 제안 하나의 상세 (수정 창에 채울 값)
export function useProposalQuery(proposalId: number) {
  return useQuery({
    queryKey: queryKeys.proposal(proposalId),
    queryFn: () => getProposal(proposalId),
  });
}

// 제안 홈. 회차 분석이 끝나면 다시 받음 (queries/attempts.ts의 상태 확인이 무효화)
// enabled: 주소의 제안 번호가 잘못됐을 때 받지 않게 (리포트 틀이 씀)
export function useProposalHomeQuery(proposalId: number, options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: queryKeys.proposalHome(proposalId),
    queryFn: () => getProposalHome(proposalId),
    enabled: options.enabled ?? true,
  });
}

// 고친 뒤 그 제안의 상세와 내 제안 목록을 다시 받음
export function useUpdateProposalMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ProposalUpdateRequest) => updateProposal(proposalId, body),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.proposal(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
    },
  });
}

// 지운 뒤 내 제안 목록을 다시 받음. 지운 제안의 상세는 캐시에서 없앰 (다시 받으려다 404가 나지 않게)
export function useDeleteProposalMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteProposal,
    onSuccess: (_data, proposalId) => {
      queryClient.removeQueries({ queryKey: queryKeys.proposal(proposalId) });
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
    },
  });
}
