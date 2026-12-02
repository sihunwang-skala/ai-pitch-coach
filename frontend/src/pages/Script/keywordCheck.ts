// pages/Script/keywordCheck.ts — '키워드 반영' 카드에 보일 글과 숫자 계산
// 어느 장에 들어 있는지는 서버가 세어서 줌 (ScriptKeyword.slideNos)
import type { ScriptKeyword, ScriptSlide } from '@/types/api';

// 그 키워드가 한 장에라도 들어 있는지
export function isIncluded(keyword: ScriptKeyword): boolean {
  return keyword.slideNos.length > 0;
}

// 빠진 키워드가 위로 오게 줄 세움 (원래 순서는 그대로 두고 새 배열을 만듦)
export function sortMissingFirst(keywords: ScriptKeyword[]): ScriptKeyword[] {
  return [...keywords].sort((a, b) => Number(isIncluded(a)) - Number(isIncluded(b)));
}

// 키워드 아래 작은 글. 예) '3장 · 14장' / 없으면 '어느 장에도 없어요'
export function getPlaceText(slideNos: number[]): string {
  if (slideNos.length === 0) return '어느 장에도 없어요';
  return slideNos.map((slideNo) => `${slideNo}장`).join(' · ');
}

// 한 장에라도 들어 있는 키워드 수 (제목 오른쪽 '5 / 6'의 5)
export function countIncluded(keywords: ScriptKeyword[]): number {
  return keywords.filter((keyword) => isIncluded(keyword)).length;
}

// 공백·줄바꿈을 빼고 비교 (서버 ScriptAssembler.includes와 같은 규칙). 빈 키워드는 없는 것으로 봄
function includesCompact(text: string | null, keyword: string): boolean {
  const compactKeyword = keyword.replace(/\s/g, '');
  return text !== null && compactKeyword !== '' && text.replace(/\s/g, '').includes(compactKeyword);
}

// 빠진 키워드를 넣을 장 — 위치를 추천해 주는 엔진 API가 아직 없어서 화면에서 정함
// 1) 장표에 적힌 글(sourceText)이나 제목에 그 키워드가 있는 첫 장 (그 장을 말할 때 꺼내기 좋음)
// 2) 없으면 지금 쓰고 있는 장
export function findPlaceSlideNo(
  keyword: ScriptKeyword,
  slides: ScriptSlide[],
  currentNo: number,
): number {
  const found = slides.find(
    (slide) =>
      includesCompact(slide.sourceText, keyword.text) || includesCompact(slide.title, keyword.text),
  );
  return found?.slideNo ?? currentNo;
}
