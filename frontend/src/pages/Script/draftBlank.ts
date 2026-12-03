// pages/Script/draftBlank.ts — '빈 장 AI 초안 쓰기'의 순서·멈춤 규칙 (화면 없이 계산만, #306 은주 님·승민 님 리뷰)
// 빈 장마다 AI '이 장 다시 쓰기'(REWRITE)를 한 장씩 부르고 저장. 그 장의 글 문제(근거 없는 숫자·표시 빠짐 등)면 다음 장으로 넘어가고,
// 그 밖의 실패(하루 한도 · 엔진 시간 초과·연결 실패 · 로그인 끊김 · 저장 실패 등)면 거기서 멈춤
import { ApiError } from '@/api/client';

// 한 번에 쓰는 최대 장 수 — 장마다 팀 하루 한도(script-rewrite 100번)를 한 번씩 써서, 한 사람이 한 번에 다 쓰지 않게
export const MAX_DRAFT_SLIDES = 20;

// 그 장의 글 문제라 다음 장은 될 수 있는 코드 → 건너뛰고 계속. 그 밖(엔진 시간 초과·연결 실패·한도·네트워크 오류 등)은 전부 멈춤
// 멈출 코드를 고르면 빠뜨린 코드(예: ENGINE_TIMEOUT — 장마다 2분 기다리고 한도도 안 돌려줌)에서 계속 돌아서, 건너뛸 코드를 고름 (#306 승민 님)
const SKIP_CODES = new Set([
  'SCRIPT_REWRITE_UNVERIFIED_NUMBER',
  'SCRIPT_REWRITE_MISSING_MARKS',
  'SCRIPT_REWRITE_REJECTED',
  'SCRIPT_REWRITE_TOO_LONG',
  'SCRIPT_REWRITE_CHANGED_MEANING', // AI가 숫자의 조건·뜻을 바꿈 (작업 명세 C7, 백엔드 W-B6) — 그 장만 건너뜀
]);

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
  return !(cause instanceof ApiError && cause.code !== null && SKIP_CODES.has(cause.code));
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
