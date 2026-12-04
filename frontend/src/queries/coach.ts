// src/queries/coach.ts — AI 코치: 묻기 · 창을 열 때 첫 말 · 추천 문장을 스크립트에 넣기
// 답은 대화창이 들고 있고 캐시에 넣지 않음 (같은 질문도 매번 새로 물음)
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { askCoach, getCoachOpener } from '@/api/coach';
import { queryKeys } from '@/api/queryKeys';
import { syncScript, updateScriptSlide } from '@/api/script';
import { insertSentence } from '@/components/CoachChat/coachRules';
import type { CoachSuggestion, ScriptView } from '@/types/api';

export function useAskCoachMutation(proposalId: number, attemptId: number | null) {
  return useMutation({
    mutationFn: (question: string) => askCoach(proposalId, attemptId, question),
  });
}

// 창을 열 때 첫 말. 회차가 없으면(리허설 전) 셀 것이 없어서 부르지 않음. 창이 열려 있는 동안 한 번만 받음
export function useCoachOpenerQuery(
  proposalId: number | null,
  attemptId: number | null,
  enabled: boolean,
) {
  return useQuery({
    queryKey: queryKeys.coachOpener(proposalId ?? 0, attemptId),
    queryFn: () => getCoachOpener(proposalId ?? 0, attemptId),
    enabled: enabled && proposalId !== null && attemptId !== null,
    staleTime: Infinity, // 같은 회차 기준이면 다시 세도 같음
    retry: false, // 못 받으면 기본 인사로 (첫 말은 없어도 됨)
  });
}

// 추천 문장을 그 장 스크립트에 넣고 저장. 넣기 직전에 스크립트를 새로 받아 그 글에 넣음 (그 사이 고친 글을 덮지 않게)
// 성공하면 서버가 돌려준 화면 전체 값을 스크립트 캐시에 넣음 → 스크립트 화면을 열면 바로 보임
// 넣기 mutation의 키 — 스크립트 화면이 코치 넣기 · 키워드 넣기가 가는 중인지 세어 서로 겹치지 않게 막음 (pages/Script/insertGuard.ts)
export function insertSuggestionKey(proposalId: number) {
  return ['insertSuggestion', proposalId] as const;
}

// 추천 문장을 그 제안의 장에 넣고 저장 (제안을 인자로 고정 — 빠진 키워드 한 번에 넣기는 시작한 제안에만 넣어야 해서 따로 씀)
export async function insertSuggestionInto(
  proposalId: number,
  suggestion: CoachSuggestion,
): Promise<ScriptView> {
  const script = await syncScript(proposalId);
  const slide = script.slides.find((item) => item.slideNo === suggestion.slideNo);
  if (slide === undefined) throw new Error(`${suggestion.slideNo}장을 찾지 못했어요`);
  return updateScriptSlide(
    proposalId,
    suggestion.slideNo,
    insertSentence(slide.text, suggestion.text, suggestion.after),
  );
}

export function useInsertSuggestionMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: insertSuggestionKey(proposalId),
    mutationFn: (suggestion: CoachSuggestion) => insertSuggestionInto(proposalId, suggestion),
    onMutate: () => queryClient.cancelQueries({ queryKey: queryKeys.script(proposalId) }),
    onSuccess: (saved) => queryClient.setQueryData(queryKeys.script(proposalId), saved),
  });
}
