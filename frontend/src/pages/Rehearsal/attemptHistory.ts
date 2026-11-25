// pages/Rehearsal/attemptHistory.ts — '지난 리허설' 목록에 쓰는 계산 (회차 목록 API의 값을 화면 글자로)
// 회차 목록: GET /api/proposals/{proposalId}/attempts (queries/attempts.ts의 useAttemptsQuery)
import type { AttemptStatus, AttemptSummary, VideoSource } from '@/types/api';
import { formatMonthDay, formatTime } from '@/utils/date';
import { formatDuration } from '@/utils/duration';

// 올린 방식 → 화면 글자
export const SOURCE_TEXT: Record<VideoSource, string> = {
  UPLOAD: '영상 올림',
  RECORDING: '실시간',
  ENGINE: '가져옴',
};

// 회차 상태 → 칩에 넣을 글자와 색 (색 이름은 shared.module.css의 good · warn · bad)
export const STATUS_CHIP: Record<AttemptStatus, { text: string; tone: 'good' | 'warn' | 'bad' }> = {
  UPLOADING: { text: '올리는 중', tone: 'warn' },
  ANALYZING: { text: '분석 중', tone: 'warn' },
  DONE: { text: '분석 완료', tone: 'good' },
  FAILED: { text: '분석 실패', tone: 'bad' },
};

// 최근 회차가 위로 오게 줄 세운 새 배열
export function sortNewestFirst(attempts: AttemptSummary[]): AttemptSummary[] {
  return [...attempts].sort((a, b) => b.attemptNo - a.attemptNo);
}

// 목록 한 줄의 설명 글 — 예 '11.18 19:12 · 4분 56초 · 실시간'
export function describeAttempt(attempt: AttemptSummary): string {
  const parts: string[] = [];
  if (attempt.rehearsedAt !== null) {
    parts.push(`${formatMonthDay(attempt.rehearsedAt)} ${formatTime(attempt.rehearsedAt)}`);
  }
  if (attempt.durationSec !== null) {
    parts.push(formatDuration(Math.round(attempt.durationSec)));
  }
  parts.push(SOURCE_TEXT[attempt.videoSource]);
  return parts.join(' · ');
}

// 아직 분석 중인 회차만 고름 (다시 들어왔을 때 이어서 지켜볼 회차)
export function findAnalyzing(attempts: AttemptSummary[]): AttemptSummary[] {
  return attempts.filter((item) => item.status === 'ANALYZING');
}
