// pages/Script/scriptSlides.ts — 장 목록에서 화면에 필요한 값을 꺼내는 계산
import type { ScriptRewriteMode, ScriptRewriteResult, ScriptSlide } from '@/types/api';

// 'AI로 고치기' 버튼들 (피그마 순서)
export const REWRITE_TOOLS: { mode: ScriptRewriteMode; label: string }[] = [
  { mode: 'REWRITE', label: '이 장 다시 쓰기' },
  { mode: 'SHORTER', label: '더 짧게' },
  { mode: 'TONE', label: '말투 바꾸기' },
];

// 글이 빈 장인지 ('빈 장 AI 초안 쓰기'가 채울 장)
export function isBlankSlide(slide: ScriptSlide): boolean {
  return slide.text.trim() === '';
}

// 장은 있는데 모든 장의 글이 비었는지 (발표자 노트가 없는 pptx · pdf를 올렸을 때)
// 처음 글은 pptx 발표자 노트 — 비었으면 '빈 장 AI 초안 쓰기'(장마다 REWRITE)나 발표 대본 올리기로 채움
export function isAllBlank(slides: ScriptSlide[]): boolean {
  return slides.length > 0 && slides.every(isBlankSlide);
}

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

// 글을 멈춘 뒤 이만큼 지나면 저장 (입력 칸에서 나가거나 장을 바꾸면 바로)
export const AUTOSAVE_DELAY_MS = 1500;

// 스크립트 아래 오른쪽 글 (피그마 '자동 저장됨')
// 저장 중 → 저장 못 함(실패) → 쓰는 중(쓴 글이 저장된 글과 다름) → 자동 저장됨 순서로 봄
// 쓰는 중과 저장 중은 모두 '임시 저장 중' — 멈추면 곧 저장되고, 저장이 끝나면 '자동 저장됨'
// 실패는 다음 저장이 가기 전까지 '저장 못 함'으로 남음 (쓰는 중이어도 실패를 가리지 않게)
export function getSaveText(isSaving: boolean, isSaveFailed: boolean, isDirty: boolean): string {
  if (isSaving) return '임시 저장 중';
  if (isSaveFailed) return '저장 못 함';
  if (isDirty) return '임시 저장 중';
  return '자동 저장됨';
}

// 지금 쓴 글(draft)을 저장하러 보낼지 — 저장된 글과 같거나, 바로 전에 보낸 글과 같으면 보내지 않음
// (멈춰서 보낸 저장이 가는 중에 칸에서 나가도 같은 글을 두 번 보내지 않게)
export function shouldSave(draft: string, savedText: string, lastSent: string | null): boolean {
  return draft !== savedText && draft !== lastSent;
}
