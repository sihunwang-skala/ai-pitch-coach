// src/queries/script.ts — 발표 스크립트 조회·저장·AI로 고치기 훅
import { useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getScript, rewriteScriptSlide, updateScriptSlide } from '@/api/script';
import { queryKeys } from '@/api/queryKeys';
import type { ScriptRewriteMode, ScriptView } from '@/types/api';

const IMAGE_POLL_MS = 5000; // 장표 그림을 기다리며 다시 받는 간격
// 그림이 없는 것을 본 뒤 이만큼 기다려도 없으면 그만. 서버에 '만드는 중' 상태가 없어서 못 만든 것과 구분이 안 됨
const IMAGE_WAIT_MS = 60000;

// 그림을 기다리는 중인지 = 장은 있는데 그림이 하나도 없음
// 그림은 다 만든 뒤 한꺼번에 생겨서(서버가 그림 수를 한 번에 저장), 일부만 있는 것은 기다려도 안 바뀌는 경우
// (줄이 옛 자료 것이거나 그 장만 주소를 못 만듦) → 그때는 다시 받지 않음. 다시 받으면 주소가 새로 만들어져
// 이미 보이던 그림까지 다시 내려받게 됨 (#171 승민 님)
export function isWaitingForImages(script: ScriptView | undefined): boolean {
  if (script === undefined || script.slides.length === 0) return false;
  return script.slides.every((slide) => slide.imageUrl === null);
}

// 그림을 기다리기 시작한 때(waitingSince)와 지금으로, 다시 받을 간격과 다음에 기억할 시작 때를 정함 (계산만)
// - 기다릴 그림이 없으면 간격 없음(false), 시작 때를 지움 → 다음에 다시 그림이 없어지면(자료를 다시 올림) 새로 1분을 셈
// - 기다리는 중이면 처음 본 때부터 IMAGE_WAIT_MS 동안만 IMAGE_POLL_MS마다
export function nextImagePoll(
  script: ScriptView | undefined,
  waitingSince: number | null,
  now: number,
): { interval: number | false; waitingSince: number | null } {
  if (!isWaitingForImages(script)) return { interval: false, waitingSince: null };
  const since = waitingSince ?? now;
  return { interval: now - since < IMAGE_WAIT_MS ? IMAGE_POLL_MS : false, waitingSince: since };
}

// 장마다의 스크립트와 키워드 (받기 전에는 data가 undefined)
// 장표 그림은 자료를 올린 뒤 서버가 뒤에서 만들어서, 처음엔 없다가 몇 초 뒤에 생김 → 없는 동안 1분쯤 다시 받아 봄
// 기다린 시간은 화면을 열 때마다, 그리고 그림이 생겼다가 다시 없어질 때마다 새로 셈
// (받은 횟수로 세면 같은 탭에서 오래 본 뒤 자료를 다시 올렸을 때 이미 다 써 버려 기다리지 않음 — #171 승민 님)
export function useScriptQuery(proposalId: number) {
  const waitingSince = useRef<number | null>(null);
  return useQuery({
    queryKey: queryKeys.script(proposalId),
    queryFn: () => getScript(proposalId),
    refetchInterval: (query) => {
      const next = nextImagePoll(query.state.data, waitingSince.current, Date.now());
      waitingSince.current = next.waitingSince;
      return next.interval;
    },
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
