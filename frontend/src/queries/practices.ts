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
import {
  isAnalyzing,
  strongerLock,
  submitPractice,
  type PracticeInput,
  type PracticeLock,
} from '@/pages/Report/practiceRules';

const POLL_MS = 3000; // 분석 중인 연습이 있으면 이 간격으로 목록을 다시 받음

// 그 메시지의 연습 목록 — 상태·완료 횟수는 목록으로 갱신 (분석 중이면 3초마다)
export function usePracticesQuery(proposalId: number, attemptId: number, messageId: string) {
  return useQuery({
    queryKey: queryKeys.practices(proposalId, attemptId, messageId),
    queryFn: () => getPractices(proposalId, attemptId, messageId),
    refetchInterval: (query) => (isAnalyzing(query.state.data ?? []) ? POLL_MS : false),
  });
}

// 서버가 한도 응답으로 확정한 그 문장의 잠금 이유 (없으면 null). 창이 닫혀도 캐시에 남고, 로그인이 바뀌면 queryClient.clear로 지워짐
// 서버에 묻지 않음 — 보내기 훅이 한도 응답을 받을 때만 채움 (#365 지원 님)
export function usePracticeLimitQuery(
  proposalId: number,
  attemptId: number,
  messageId: string,
): PracticeLock | null {
  const { data } = useQuery({
    queryKey: queryKeys.practiceLimit(proposalId, attemptId, messageId),
    queryFn: () => null as PracticeLock | null,
    enabled: false,
    staleTime: Infinity,
    gcTime: Infinity,
  });
  return data ?? null;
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
    // 한도 응답은 창 밖(캐시)에 남김 — 보내는 중에 창을 닫아도 남게 훅에서 (mutate 쪽 콜백은 창이 닫히면 안 불림)
    // 완료 3번(done)이 만들기 10번(tries)보다 먼저라 done은 tries로 덮지 않음
    onSuccess: (outcome, input) => {
      if (outcome.kind !== 'limit') return;
      queryClient.setQueryData<PracticeLock | null>(
        queryKeys.practiceLimit(proposalId, attemptId, input.messageId),
        (known) => strongerLock(known, outcome.lock),
      );
    },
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
