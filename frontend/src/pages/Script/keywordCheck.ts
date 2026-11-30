// pages/Script/keywordCheck.ts — '키워드 반영' 카드에 보일 글과 숫자 계산
// 어느 장에 들어 있는지는 서버가 세어서 줌 (ScriptKeyword.slideNos)
import type { ScriptKeyword } from '@/types/api';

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
