// pages/Script/draftBlank.ts — '빈 장 AI 초안 쓰기'의 순서·멈춤 규칙 (화면 없이 계산만, #306 은주 님·승민 님 리뷰)
// 빈 장마다 AI '이 장 다시 쓰기'(REWRITE)를 한 장씩 부르고 저장. 한 장이 실패해도(근거 없는 숫자·표시 빠짐 등) 다음 장으로 넘어가고,
// 다시 눌러도 소용없는 실패(하루 한도 · AI 연결 안 됨 · 로그인 끊김)면 거기서 멈춤
import { ApiError } from '@/api/client';

// 한 번에 쓰는 최대 장 수 — 장마다 팀 하루 한도(script-rewrite 100번)를 한 번씩 써서, 한 사람이 한 번에 다 쓰지 않게
export const MAX_DRAFT_SLIDES = 20;

// 이 코드면 뒤 장도 똑같이 실패하니 멈춤
const STOP_CODES = new Set(['SCRIPT_REWRITE_DAILY_LIMIT', 'SCRIPT_REWRITE_UNAVAILABLE']);

export interface DraftFailure {
  slideNo: number;
  message: string;
}

export interface DraftResult {
  written: number[]; // 초안을 쓰고 저장한 장
  failed: DraftFailure[]; // 건너뛴 장과 이유
  stopped: string | null; // 멈춘 이유 (서버 문구). 끝까지 갔으면 null
}

export interface DraftSteps {
  draft: (slideNo: number) => Promise<string>; // AI가 쓴 글
  save: (slideNo: number, text: string) => Promise<void>;
  onProgress: (done: number, total: number) => void; // done = 끝낸 장 수 (쓴 것 + 건너뛴 것)
}

function shouldStop(cause: unknown): boolean {
  return (
    cause instanceof ApiError &&
    (cause.status === 401 ||
      cause.status === 429 ||
      (cause.code !== null && STOP_CODES.has(cause.code)))
  );
}

function messageOf(cause: unknown): string {
  return cause instanceof Error ? cause.message : 'AI 초안을 쓰지 못했어요.';
}

export async function runDraft(slideNos: number[], steps: DraftSteps): Promise<DraftResult> {
  const result: DraftResult = { written: [], failed: [], stopped: null };
  steps.onProgress(0, slideNos.length);
  for (const [index, slideNo] of slideNos.entries()) {
    try {
      await steps.save(slideNo, await steps.draft(slideNo));
      result.written.push(slideNo);
    } catch (cause) {
      if (shouldStop(cause)) {
        result.stopped = messageOf(cause);
        return result;
      }
      result.failed.push({ slideNo, message: messageOf(cause) });
    }
    steps.onProgress(index + 1, slideNos.length);
  }
  return result;
}

// 끝난 뒤 보여 줄 한 줄. 다 썼으면 null
export function describeDraft(result: DraftResult, remaining: number): string | null {
  const parts: string[] = [];
  if (result.written.length > 0) parts.push(`${result.written.length}장에 초안을 썼어요.`);
  if (result.failed.length > 0) {
    const nos = result.failed.map((failure) => failure.slideNo).join(', ');
    parts.push(`${nos}장은 AI가 쓴 글을 쓸 수 없어서 건너뛰었어요 (${result.failed[0].message}).`);
  }
  if (result.stopped !== null) parts.push(`중간에 멈췄어요: ${result.stopped}`);
  if (remaining > 0 && result.stopped === null) {
    parts.push(
      `한 번에 ${MAX_DRAFT_SLIDES}장까지 써요. 남은 빈 장 ${remaining}장은 다시 눌러 주세요.`,
    );
  }
  if (result.failed.length === 0 && result.stopped === null && remaining === 0) return null;
  return parts.join(' ');
}
