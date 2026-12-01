// src/queries/script.ts — 발표 스크립트 조회·저장·AI로 고치기 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getScript, rewriteScriptSlide, updateScriptSlide } from '@/api/script';
import { queryKeys } from '@/api/queryKeys';
import type { ScriptRewriteMode, ScriptView } from '@/types/api';

const IMAGE_POLL_MS = 5000; // 장표 그림을 기다리며 다시 받는 간격
const IMAGE_POLL_MAX = 12; // 이만큼 받아도 없으면 그만 (약 1분). 서버에 '만드는 중' 상태가 없어서 못 만든 것과 구분이 안 됨

// 그림이 아직 없는 장이 있는지 (장이 없으면 기다릴 그림도 없음)
export function isWaitingForImages(script: ScriptView | undefined): boolean {
  return script !== undefined && script.slides.some((slide) => slide.imageUrl === null);
}

// 장마다의 스크립트와 키워드 (받기 전에는 data가 undefined)
// 장표 그림은 자료를 올린 뒤 서버가 뒤에서 만들어서, 처음엔 없다가 몇 초 뒤에 생김 → 없는 동안 몇 번 다시 받아 봄
export function useScriptQuery(proposalId: number) {
  return useQuery({
    queryKey: queryKeys.script(proposalId),
    queryFn: () => getScript(proposalId),
    refetchInterval: (query) =>
      isWaitingForImages(query.state.data) && query.state.dataUpdateCount <= IMAGE_POLL_MAX
        ? IMAGE_POLL_MS
        : false,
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
    // 저장하는 동안 가고 있던 '다시 받기'(장표 그림 기다리기)는 버림 — 늦게 온 옛 글이 방금 저장한 글을 덮지 않게
    onMutate: () => queryClient.cancelQueries({ queryKey: queryKeys.script(proposalId) }),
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
