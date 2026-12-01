// src/queries/script.ts — 발표 스크립트 조회·저장·AI로 고치기 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getScript, rewriteScriptSlide, updateScriptSlide } from '@/api/script';
import { queryKeys } from '@/api/queryKeys';
import type { ScriptRewriteMode } from '@/types/api';

// 장마다의 스크립트와 키워드 (받기 전에는 data가 undefined)
export function useScriptQuery(proposalId: number) {
  return useQuery({
    queryKey: queryKeys.script(proposalId),
    queryFn: () => getScript(proposalId),
  });
}

// 한 장을 저장할 때 넘기는 값
export interface SaveSlideInput {
  slideNo: number;
  text: string;
}

// 한 장의 글을 저장. 성공하면 서버가 돌려준 화면 전체 값을 캐시에 바로 넣음 (다시 받지 않아도 화면이 바뀜)
export function useSaveSlideScriptMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: SaveSlideInput) => updateScriptSlide(proposalId, input.slideNo, input.text),
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKeys.script(proposalId), saved);
    },
  });
}

// AI로 고칠 때 넘기는 값
export interface RewriteSlideInput {
  slideNo: number;
  mode: ScriptRewriteMode;
}

// AI가 고친 글을 받음 (저장은 하지 않음 → 받은 쪽에서 저장을 따로 부름)
export function useRewriteSlideMutation(proposalId: number) {
  return useMutation({
    mutationFn: (input: RewriteSlideInput) =>
      rewriteScriptSlide(proposalId, input.slideNo, input.mode),
  });
}
