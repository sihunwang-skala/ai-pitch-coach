// src/lib/analysisWatch.ts — 분석 중 창을 닫은 뒤에도 지켜보는 회차 목록 (헤더의 알림이 이 목록을 보여 줌)
// 메모리에만 들고 있어서 새로고침하면 비워짐. 제안 밖 화면(내 제안)으로 나가도 남아 있음
import type { VideoSource } from '@/types/api';

export interface WatchedAnalysis {
  proposalId: number;
  attemptId: number;
  source: VideoSource; // 실패했을 때 다시 하러 갈 화면을 고르는 데 씀 (상태 응답에는 없어서 여기 들고 있음)
}

let watched: WatchedAnalysis[] = [];
// 사용자가 알림에서 ×로 지운 회차. 화면에 다시 들어와도 저절로 다시 올리지 않으려고 기억함 (새로고침하면 비워짐)
const dismissed = new Set<number>();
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
// 사용자가 직접 한 일(분석 중 창을 닫음)에 씀 — 전에 알림에서 지운 회차여도 다시 올림
export function watchAnalysis(proposalId: number, attemptId: number, source: VideoSource) {
  dismissed.delete(attemptId);
  if (watched.some((item) => item.attemptId === attemptId)) return;
  // 배열을 고치지 않고 새 배열로 바꿈 — 그래야 화면이 목록이 바뀐 것을 알아챔
  watched = [...watched, { proposalId, attemptId, source }];
  notify();
}

// 화면에 다시 들어왔을 때 분석 중인 회차를 저절로 이어서 지켜봄
// watchAnalysis와 달리, 사용자가 알림에서 지운 회차는 다시 올리지 않음
export function resumeWatching(proposalId: number, attemptId: number, source: VideoSource) {
  if (dismissed.has(attemptId)) return;
  watchAnalysis(proposalId, attemptId, source);
}

// 이 회차를 목록에서 뺌 (알림의 버튼을 눌러 그 화면으로 갔을 때, 분석 중 창으로 다시 열었을 때)
export function stopWatching(attemptId: number) {
  // 그 회차만 뺀 새 배열로 바꿈 (새 배열이어야 화면이 목록이 바뀐 것을 알아챔)
  watched = watched.filter((item) => item.attemptId !== attemptId);
  notify();
}

// 사용자가 알림에서 ×를 눌러 지움 — 목록에서 빼고, 저절로 다시 올라오지 않게 기억해 둠
export function dismissWatching(attemptId: number) {
  dismissed.add(attemptId);
  stopWatching(attemptId);
}

export function resetWatchedAnalyses() {
  watched = [];
  dismissed.clear();
  notify();
}
