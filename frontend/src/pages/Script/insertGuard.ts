// pages/Script/insertGuard.ts — 스크립트에 문장을 넣기 전에 막을지 (AI 코치 [스크립트에 넣기] · 키워드 반영 [넣기])
// 넣기는 "최신 글 받기 → 넣은 글 저장"이라, 두 넣기나 넣기와 'AI로 고치기'가 겹치면 늦게 끝난 쪽이 앞의 글을 덮음 (#257 은주 님)
// → 하나가 가는 동안 다른 넣기는 막고, 넣는 동안 'AI로 고치기'도 끔

export const REWRITING_TEXT = 'AI가 스크립트를 고치는 중이에요. 끝난 뒤에 넣어 주세요.';
export const INSERTING_TEXT = '다른 문장을 넣는 중이에요. 끝난 뒤에 다시 넣어 주세요.';

// 넣기를 막는 이유. 막지 않으면 null
// isRewriting: AI로 고치는 중 / isInserting: 다른 넣기가 저장을 기다리거나 넣는 중
export function getInsertBlockReason(isRewriting: boolean, isInserting: boolean): string | null {
  if (isRewriting) return REWRITING_TEXT;
  if (isInserting) return INSERTING_TEXT;
  return null;
}
