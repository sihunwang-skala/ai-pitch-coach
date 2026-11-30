// src/queries/coach.ts — AI 코치에게 묻기. 답은 대화창이 들고 있고 캐시에 넣지 않음 (같은 질문도 매번 새로 물음)
import { useMutation } from '@tanstack/react-query';
import { askCoach } from '@/api/coach';

export function useAskCoachMutation(proposalId: number, attemptId: number) {
  return useMutation({
    mutationFn: (question: string) => askCoach(proposalId, attemptId, question),
  });
}
