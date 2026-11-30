// src/queries/keyMessages.ts — 자료 올리기 '핵심 키워드' 조회·저장·AI 초안 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getKeyMessages, suggestKeyMessages, updateKeyMessages } from '@/api/keyMessages';
import { queryKeys } from '@/api/queryKeys';
import type { KeyMessagesUpdateRequest } from '@/types/api';

// 핵심 키워드 목록 (받기 전에는 data가 undefined)
export function useKeyMessagesQuery(proposalId: number) {
  return useQuery({
    queryKey: queryKeys.keyMessages(proposalId),
    queryFn: () => getKeyMessages(proposalId),
  });
}

// 목록을 통째로 저장. 성공하면 서버가 돌려준 목록을 캐시에 바로 넣음 (다시 받지 않아도 화면이 바뀜)
export function useSaveKeyMessagesMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (messages: KeyMessagesUpdateRequest['messages']) =>
      updateKeyMessages(proposalId, messages),
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKeys.keyMessages(proposalId), saved);
    },
  });
}

// AI 초안 후보만 받음 (저장은 화면이 목록에 넣은 뒤 useSaveKeyMessagesMutation으로)
export function useSuggestKeyMessagesMutation(proposalId: number) {
  return useMutation({
    mutationFn: () => suggestKeyMessages(proposalId),
  });
}
