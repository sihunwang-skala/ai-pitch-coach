// pages/Script/scriptSlides.ts — 장 목록에서 화면에 필요한 값을 꺼내는 계산
import type { ScriptRewriteMode, ScriptSlide } from '@/types/api';

// 'AI로 고치기' 버튼들 (피그마 순서)
export const REWRITE_TOOLS: { mode: ScriptRewriteMode; label: string }[] = [
  { mode: 'REWRITE', label: '이 장 다시 쓰기' },
  { mode: 'SHORTER', label: '더 짧게' },
  { mode: 'TONE', label: '말투 바꾸기' },
];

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
