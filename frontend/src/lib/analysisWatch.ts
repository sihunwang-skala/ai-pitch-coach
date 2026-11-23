// src/lib/analysisWatch.ts — 분석 중 창을 닫은 뒤에도 지켜보는 회차 목록 (헤더의 알림이 이 목록을 보여 줌)
// 메모리에만 들고 있어서 새로고침하면 비워짐. 제안 밖 화면(내 제안)으로 나가도 남아 있음
import type { VideoSource } from '@/types/api';

export interface WatchedAnalysis {
  proposalId: number;
  attemptId: number;
  source: VideoSource; // 실패했을 때 다시 하러 갈 화면을 고르는 데 씀 (상태 응답에는 없어서 여기 들고 있음)
}

let watched: WatchedAnalysis[] = [];
const listeners = new Set<() => void>();

function notify() {
  listeners.forEach((listener) => listener());
}

export function getWatchedAnalyses(): WatchedAnalysis[] {
  return watched;
}

export function subscribeWatchedAnalyses(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

// 이 회차를 지켜보기 시작함. 이미 지켜보는 회차면 그대로 둠
export function watchAnalysis(proposalId: number, attemptId: number, source: VideoSource) {
  if (watched.some((item) => item.attemptId === attemptId)) return;
  // 배열을 고치지 않고 새 배열로 바꿈 — 그래야 화면이 목록이 바뀐 것을 알아챔
  watched = [...watched, { proposalId, attemptId, source }];
  notify();
}

// 이 회차를 목록에서 뺌 (알림을 지우거나, 알림의 버튼을 눌러 그 화면으로 갔을 때)
export function stopWatching(attemptId: number) {
  // 그 회차만 뺀 새 배열로 바꿈 (새 배열이어야 화면이 목록이 바뀐 것을 알아챔)
  watched = watched.filter((item) => item.attemptId !== attemptId);
  notify();
}
