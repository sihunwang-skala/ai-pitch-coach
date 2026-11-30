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

// 스크립트 아래 오른쪽 글 (피그마 '자동 저장됨')
export function getSaveText(isSaving: boolean): string {
  return isSaving ? '저장 중…' : '자동 저장됨';
}
