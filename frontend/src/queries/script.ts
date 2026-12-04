// src/queries/script.ts — 발표 스크립트 조회·저장·AI로 고치기 훅
import { useRef } from 'react';
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import {
  deleteScriptImport,
  syncScript,
  importScript,
  rewriteScriptSlide,
  updateScriptSlide,
} from '@/api/script';
import { queryKeys } from '@/api/queryKeys';
import { runDraft } from '@/pages/Script/draftBlank';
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

// 어느 자료의 그림을 언제부터 기다렸는지
export interface ImageWait {
  slidesKey: string | null; // 기다리는 자료 (ScriptView.slidesKey)
  since: number; // 그 자료의 그림이 없는 것을 처음 본 때 (ms)
}

// 지금까지의 기다림(wait)과 지금으로, 다시 받을 간격과 다음에 기억할 기다림을 정함 (계산만)
// - 기다릴 그림이 없으면 간격 없음(false), 기다림을 지움
// - 기다리는 중이면 그 자료를 처음 본 때부터 IMAGE_WAIT_MS 동안만 IMAGE_POLL_MS마다
// - 자료가 바뀌었으면(slidesKey가 다름) 새로 셈 — 옛 자료에서 1분을 다 썼어도 새 자료의 그림은 다시 기다림 (#171 지원 님)
export function nextImagePoll(
  script: ScriptView | undefined,
  wait: ImageWait | null,
  now: number,
): { interval: number | false; wait: ImageWait | null } {
  if (script === undefined || !isWaitingForImages(script)) return { interval: false, wait: null };
  const current: ImageWait =
    wait !== null && wait.slidesKey === script.slidesKey
      ? wait
      : { slidesKey: script.slidesKey, since: now };
  return { interval: now - current.since < IMAGE_WAIT_MS ? IMAGE_POLL_MS : false, wait: current };
}

// 장마다의 스크립트와 키워드 (받기 전에는 data가 undefined)
// 장표 그림은 자료를 올린 뒤 서버가 뒤에서 만들어서, 처음엔 없다가 몇 초 뒤에 생김 → 없는 동안 1분쯤 다시 받아 봄
// 기다린 시간은 자료(slidesKey)마다 따로, 화면을 열 때마다 새로 셈
// (받은 횟수로 세면 저장할 때도 늘고 자료를 다시 올려도 이어져서, 새 자료의 그림을 기다리지 않게 됨 — #171 승민 님 · 지원 님)
export function useScriptQuery(proposalId: number) {
  const wait = useRef<ImageWait | null>(null);
  return useQuery({
    queryKey: queryKeys.script(proposalId),
    queryFn: () => syncScript(proposalId),
    refetchInterval: (query) => {
      const next = nextImagePoll(query.state.data, wait.current, Date.now());
      wait.current = next.wait;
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
      // 대본이 바뀌면 그 장 메시지의 사전 코칭 판본도 바뀜 (서버가 고른 것을 지움) → 다시 받아 옛 선택이 남아 보이지 않게 (#347 리뷰)
      void queryClient.invalidateQueries({ queryKey: queryKeys.coachingPlans(proposalId) });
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

// 대본을 올리거나 지운 뒤 다시 받을 것: 사전 코칭(대본 판본이 바뀜) · 제안 홈과 내 제안 목록(② 완료 표시) · 스크립트
// 스크립트 다시 받기를 기다려서 돌려줌 → 받는 동안 mutation이 끝나지 않아 '발표 대본' 줄이 빈 칸으로 깜빡이지 않음
function refreshAfterScriptImport(queryClient: QueryClient, proposalId: number): Promise<void> {
  void queryClient.invalidateQueries({ queryKey: queryKeys.coachingPlans(proposalId) });
  void queryClient.invalidateQueries({ queryKey: queryKeys.proposalHome(proposalId) });
  void queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
  return queryClient.invalidateQueries({ queryKey: queryKeys.script(proposalId) });
}

// 발표 대본 파일 올리기 (자료 올리기) — 넣은 뒤 스크립트를 다시 받음 (올린 대본 기록 importedFile도 여기로 옴)
export function useImportScriptMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => importScript(proposalId, file),
    onSettled: () => refreshAfterScriptImport(queryClient, proposalId),
  });
}

// 올린 발표 대본 지우기 (자료 올리기 '발표 대본' 줄의 ✕) — 기록과 모든 장의 글이 비어서 같은 것들을 다시 받음
// 스크립트를 다시 받으면 필수 자료 판단(useRequirementContext의 hasScript)도 같은 캐시라 같이 바뀜
export function useDeleteScriptImportMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => deleteScriptImport(proposalId),
    onSettled: () => refreshAfterScriptImport(queryClient, proposalId),
  });
}

// AI 초안 만들기 진행 — 몇 장 중 몇 장째인지
export interface DraftProgress {
  done: number;
  total: number;
}

// 빈 장마다 AI 초안 쓰기 (스크립트 화면). 장표 글·제안서·RFP를 읽고 쓰는 '이 장 다시 쓰기'(REWRITE)를 빈 장에 차례로 부르고 저장
// 순서·건너뛰기·멈춤 규칙은 pages/Script/draftBlank.ts. 장마다 하루 한도(SCRIPT_REWRITE, 팀 전체 100번)를 한 번씩 씀
export function useDraftBlankSlidesMutation(
  proposalId: number,
  onProgress: (progress: DraftProgress) => void,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (slideNos: number[]) =>
      runDraft(slideNos, {
        draft: async (slideNo) => (await rewriteScriptSlide(proposalId, slideNo, 'REWRITE')).text,
        save: async (slideNo, text) => {
          await queryClient.cancelQueries({ queryKey: queryKeys.script(proposalId) });
          const saved = await updateScriptSlide(proposalId, slideNo, text);
          queryClient.setQueryData(queryKeys.script(proposalId), saved);
        },
        onProgress: (done, total) => onProgress({ done, total }),
      }),
    // 장마다가 아니라 다 끝난 뒤 한 번만 사전 코칭을 다시 받음 (멈췄어도 저장된 장이 있을 수 있어서 onSettled)
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: queryKeys.coachingPlans(proposalId) }),
  });
}
