// pages/Documents/keywordList.ts — '2. 핵심 키워드 정리' 카드의 계산
// 서버는 목록을 통째로 받음 (PUT …/key-messages, 본문 { messages: [{ text, source, why, slide }] })
// → 하나를 더하거나 지울 때마다, 지금 목록에서 '바뀐 뒤의 전체 목록'을 만들어 보냄. id만 빼고 나머지는 그대로 다시 보냄
//   (출처·근거를 안 보내면 서버가 추천 키워드를 직접 추가로 바꿔 저장함)
// 같은 방식의 본보기: pages/Qa/myQuestionList.ts
import type { KeyMessage, KeyMessageItem, KeyMessageSource } from '@/types/api';

export const MAX_KEYWORDS = 10; // 서버가 받는 최대 개수 (넘으면 400)
export const MAX_KEYWORD_LENGTH = 300; // 키워드 하나의 최대 글자 수 (넘으면 400)

// 줄 왼쪽 칩의 글과 모양 (모양 이름은 cards.module.css의 .recommend · .user)
export interface SourceChip {
  text: string;
  tone: 'recommend' | 'user';
}

// 키워드 하나를 '맨 앞'에 더한 새 목록 (피그마: 직접 추가한 줄이 맨 위)
export function withAdded(current: KeyMessage[], text: string): KeyMessageItem[] {
  return [{ text, source: 'USER', why: null, slide: null }, ...current.map(toItem)];
}

// id가 같은 키워드를 뺀 새 목록
export function withRemoved(current: KeyMessage[], id: number): KeyMessageItem[] {
  return current.filter((item) => item.id !== id).map(toItem);
}

// 저장된 한 줄 → 다시 보낼 값 (id만 뺌)
function toItem({ text, source, why, slide }: KeyMessage): KeyMessageItem {
  return { text, source, why, slide };
}

// 어디서 온 키워드인지 → 칩의 글과 모양
export function getSourceChip(source: KeyMessageSource): SourceChip {
  if (source === 'AUTO') return { text: '✦ 추천', tone: 'recommend' };
  return { text: '직접 추가', tone: 'user' };
}
