// pages/Script/scriptSlides.ts — 장 목록에서 화면에 필요한 값을 꺼내는 계산
import type { ScriptRewriteMode, ScriptRewriteResult, ScriptSlide } from '@/types/api';

// 'AI로 고치기' 버튼들 (피그마 순서)
export const REWRITE_TOOLS: { mode: ScriptRewriteMode; label: string }[] = [
  { mode: 'REWRITE', label: '이 장 다시 쓰기' },
  { mode: 'SHORTER', label: '더 짧게' },
  { mode: 'TONE', label: '말투 바꾸기' },
];

// AI로 고친 결과 중 화면이 쓰는 것 (ScriptPage → EditorCard)
export interface RewriteOutcome {
  text: string;
  notice: string | null; // getRewriteNotice
}

// AI로 고친 글과 같이 보여 줄 안내 (글은 넣었지만 사용자가 알아야 할 것). 없으면 null
// 잘림을 먼저 봄: 모르고 저장하면 뒷부분이 사라짐 (#267 리뷰)
export function getRewriteNotice(
  result: Pick<ScriptRewriteResult, 'truncated' | 'barelyShortened'>,
): string | null {
  if (result.truncated) return '고친 글이 길어서 뒷부분이 잘렸어요. 끝부분을 확인해 주세요.';
  if (result.barelyShortened) return '거의 줄지 않았어요. 한 번 더 눌러 보거나 직접 줄여 주세요.';
  return null;
}

// 장 번호로 그 장을 찾음. 번호가 null이거나 없는 번호면 undefined
export function findSlide(slides: ScriptSlide[], slideNo: number | null): ScriptSlide | undefined {
  return slides.find((slide) => slide.slideNo === slideNo);
}

// 가운데 카드 제목. 예) '7장 · 구축 방식' / 제목을 읽지 못했으면(null) '7장'
export function getSlideHeading(slide: ScriptSlide): string {
  if (slide.title === null) return `${slide.slideNo}장`;
  return `${slide.slideNo}장 · ${slide.title}`;
}

// 다음 장의 번호. 마지막 장이면 null ('다음 장 →' 버튼을 끔)
export function getNextSlideNo(slides: ScriptSlide[], currentNo: number): number | null {
  const index = slides.findIndex((slide) => slide.slideNo === currentNo);
  const next = slides[index + 1];
  return next?.slideNo ?? null;
}

// 스크립트 아래 오른쪽 글 (피그마 '자동 저장됨')
// 저장 중 → 저장 못 함(실패) → 저장 전(쓴 글이 저장된 글과 다름) → 자동 저장됨 순서로 봄
export function getSaveText(isSaving: boolean, isSaveFailed: boolean, isDirty: boolean): string {
  if (isSaving) return '저장 중…';
  if (isSaveFailed) return '저장 못 함';
  if (isDirty) return '저장 전';
  return '자동 저장됨';
}
