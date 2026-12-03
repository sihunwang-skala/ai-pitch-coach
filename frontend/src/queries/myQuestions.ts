// src/queries/myQuestions.ts — 질의응답 연습 '내가 추가한 질문' 조회·저장 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getMyQuestions, updateMyQuestions } from '@/api/myQuestions';
import { ApiError } from '@/api/client';
import { getSessionRaw } from '@/lib/session';
import type { MyQuestionsUpdateRequest } from '@/types/api';
import { queryKeys } from '@/api/queryKeys';

// 추가한 질문 목록 (받기 전에는 data가 undefined)
export function useMyQuestionsQuery(proposalId: number) {
  return useQuery({
    queryKey: queryKeys.myQuestions(proposalId),
    queryFn: () => getMyQuestions(proposalId),
  });
}

// 목록을 통째로 저장. 성공하면 서버가 돌려준 목록을 캐시에 바로 넣음 (다시 받지 않아도 화면이 바뀜)
export function useSaveMyQuestionsMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (request: MyQuestionsUpdateRequest) => updateMyQuestions(proposalId, request),
    onMutate: () => getSessionRaw(),
    onSuccess: (saved, _request, session) => {
      if (session === getSessionRaw())
        queryClient.setQueryData(queryKeys.myQuestions(proposalId), saved);
    },
    onError: (error, _request, session) => {
      if (
        session === getSessionRaw() &&
        error instanceof ApiError &&
        error.code === 'QA_QUESTIONS_CHANGED'
      ) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.myQuestions(proposalId) });
      }
    },
  });
}
