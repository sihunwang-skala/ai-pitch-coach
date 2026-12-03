// src/queries/practices.ts — 이 문장 다시 말하기(부분 연습) 훅 (작업 명세 C6)
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  analyzePractice,
  createPractice,
  getPracticeAudio,
  getPractices,
  putPracticeAudio,
  renewPracticeUploadUrl,
} from '@/api/practices';
import { queryKeys } from '@/api/queryKeys';
import { isAnalyzing, submitPractice, type PracticeInput } from '@/pages/Report/practiceRules';

const POLL_MS = 3000; // 분석 중인 연습이 있으면 이 간격으로 목록을 다시 받음

// 그 메시지의 연습 목록 — 상태·완료 횟수는 목록으로 갱신 (분석 중이면 3초마다)
export function usePracticesQuery(proposalId: number, attemptId: number, messageId: string) {
  return useQuery({
    queryKey: queryKeys.practices(proposalId, attemptId, messageId),
    queryFn: () => getPractices(proposalId, attemptId, messageId),
    refetchInterval: (query) => (isAnalyzing(query.state.data ?? []) ? POLL_MS : false),
  });
}

// 만들기 → 올리기 → 분석 접수. 결과(성공·실패 모두)는 outcome으로 돌려주고, 끝나면 목록을 다시 받음
export function useSubmitPracticeMutation(proposalId: number, attemptId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: PracticeInput) =>
      submitPractice(
        {
          create: (body) => createPractice(proposalId, attemptId, body),
          renew: (practiceId) => renewPracticeUploadUrl(proposalId, attemptId, practiceId),
          put: putPracticeAudio,
          analyze: (practiceId) => analyzePractice(proposalId, attemptId, practiceId),
        },
        input,
      ),
    onSettled: (_outcome, _error, input) =>
      queryClient.invalidateQueries({
        queryKey: queryKeys.practices(proposalId, attemptId, input.messageId),
      }),
  });
}

// 지난 녹음 다시 듣기 주소 (누를 때만 받음)
export function usePracticeAudioMutation(proposalId: number, attemptId: number) {
  return useMutation({
    mutationFn: (practiceId: number) => getPracticeAudio(proposalId, attemptId, practiceId),
  });
}
