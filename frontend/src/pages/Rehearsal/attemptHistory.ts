// pages/Rehearsal/attemptHistory.ts — '지난 리허설' 목록에 쓰는 계산 (회차 목록 API의 값을 화면 글자로)
// 회차 목록: GET /api/proposals/{proposalId}/attempts (queries/attempts.ts의 useAttemptsQuery)
import { MAX_VIDEO_MIN } from '@/api/videos';
import type { AttemptFailReason, AttemptStatus, AttemptSummary, VideoSource } from '@/types/api';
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

// 실패 문구를 두 쪽으로 나눔 — cause: 무슨 일이 있었는지 (끝 마침표 없이) / next: 어떻게 하면 되는지
// 분석 실패 창은 둘 다, 헤더 알림은 cause만 씀 (피그마 '알림 (분석 실패)'의 작은 글씨)
interface FailText {
  cause: string;
  next: string;
}

const DEFAULT_FAIL_TEXT: FailText = {
  cause: '영상을 분석하지 못했어요',
  next: '다시 올려 주세요.',
};

// source: 실시간 발표(RECORDING)는 올린 파일이 아니라 줄이거나 mp4로 바꿀 수 없어서, 길이·읽기 실패 문구를 따로 씀 (#122 인서 님 리뷰)
function getFailText(reason: AttemptFailReason | null, source: VideoSource): FailText {
  const recorded = source === 'RECORDING';
  if (reason === 'UPLOAD_INCOMPLETE')
    return { cause: '영상이 끝까지 올라가지 않았어요', next: '다시 올려 주세요.' };
  if (reason === 'VIDEO_URL_EXPIRED')
    return { cause: '분석을 기다리는 시간이 길어져서 멈췄어요', next: '영상을 다시 올려 주세요.' };
  if (reason === 'VIDEO_TOO_LONG')
    return recorded
      ? {
          cause: `발표가 ${MAX_VIDEO_MIN}분보다 길어서 분석하지 않았어요`,
          next: `${MAX_VIDEO_MIN}분 안에 끝내 주세요.`,
        }
      : {
          cause: `영상이 ${MAX_VIDEO_MIN}분보다 길어서 분석하지 않았어요`,
          next: `${MAX_VIDEO_MIN}분 안으로 줄여서 다시 올려 주세요.`,
        };
  if (reason === 'VIDEO_UNREADABLE')
    return recorded
      ? { cause: '녹화한 영상을 읽지 못했어요', next: '다시 발표해 주세요.' }
      : { cause: '영상 파일을 읽지 못했어요', next: 'mp4로 저장해서 다시 올려 주세요.' };
  if (reason === 'ANALYSIS_FAILED')
    return {
      cause: '영상을 분석하는 중에 문제가 생겼어요',
      next: '다시 올리거나 실시간으로 발표해 주세요.',
    };
  return DEFAULT_FAIL_TEXT;
}

// 실패 이유 → 화면에 보여 줄 문구 (분석 실패 창과 '지난 리허설' 목록이 같이 씀) (types/api.ts의 AttemptFailReason 설명 참고)
export function describeFail(reason: AttemptFailReason | null, source: VideoSource): string {
  const text = getFailText(reason, source);
  return `${text.cause}. ${text.next}`;
}

// 실패 이유만 짧게 (헤더 알림의 작은 글씨, 예 '녹화한 영상을 읽지 못했어요')
export function describeFailCause(reason: AttemptFailReason | null, source: VideoSource): string {
  return getFailText(reason, source).cause;
}
