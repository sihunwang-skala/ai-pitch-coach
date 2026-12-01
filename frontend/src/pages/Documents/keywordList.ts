// pages/Documents/keywordList.ts — '2. 핵심 키워드 정리' 카드의 계산
// 서버는 목록을 통째로 받음 (PUT …/key-messages, 본문 { messages: [{ text, source, why, slide }] })
// → 하나를 더하거나 지울 때마다, 지금 목록에서 '바뀐 뒤의 전체 목록'을 만들어 보냄. id만 빼고 나머지는 그대로 다시 보냄
//   (출처·근거를 안 보내면 서버가 추천 키워드를 직접 추가로 바꿔 저장함)
// 같은 방식의 본보기: pages/Qa/myQuestionList.ts
import type {
  KeyMessage,
  KeyMessageItem,
  KeyMessageSource,
  KeyMessageSuggestion,
} from '@/types/api';

export const MAX_KEYWORDS = 10; // 서버가 받는 최대 개수 (넘으면 400)
export const MAX_KEYWORD_LENGTH = 300; // 키워드 하나의 최대 글자 수 (넘으면 400)
export const MAX_WHY_LENGTH = 500; // 추천 근거(why)의 최대 글자 수 (넘으면 400, 백엔드 KeyMessage.MAX_WHY_LENGTH)

// 줄 왼쪽 칩의 글과 모양 (모양 이름은 cards.module.css의 .recommend · .user)
export interface SourceChip {
  text: string;
  tone: 'recommend' | 'user';
}

// 키워드 하나를 '맨 앞'에 더한 새 목록 (피그마: 직접 추가한 줄이 맨 위)
export function withAdded(current: KeyMessage[], text: string): KeyMessageItem[] {
  return [{ text, source: 'USER', why: null, slide: null }, ...current.map(toItem)];
}

// AI 추천을 받은 뒤의 새 목록 — 직접 추가한 줄은 그대로 위에 두고, 예전 추천 줄은 새 추천으로 바꿈
// 직접 추가한 글과 같은 추천은 빼고, 서버 최대 개수(MAX_KEYWORDS)까지만 담음
// 엔진 추천 글·근거는 길이가 정해져 있지 않아서 서버 최대 글자 수(글 MAX_KEYWORD_LENGTH, 근거 MAX_WHY_LENGTH)로 자름
// — 넘으면 저장이 400 (#146 승민 님)
export function withSuggestions(
  current: KeyMessage[],
  suggestions: KeyMessageSuggestion[],
): KeyMessageItem[] {
  const userItems = current.filter((item) => item.source === 'USER').map(toItem);
  const taken = new Set(userItems.map((item) => item.text.trim()));
  const autoItems: KeyMessageItem[] = [];
  for (const { text, why, slide } of suggestions) {
    const trimmed = text.trim().slice(0, MAX_KEYWORD_LENGTH).trim();
    if (trimmed === '' || taken.has(trimmed)) continue;
    taken.add(trimmed);
    autoItems.push({
      text: trimmed,
      source: 'AUTO',
      why: why === null ? null : why.slice(0, MAX_WHY_LENGTH),
      slide,
    });
  }
  return [...userItems, ...autoItems].slice(0, MAX_KEYWORDS);
}

// 직접 추가한 줄만으로 다 찼는지 — 그러면 추천이 들어갈 자리가 없음
// (추천 줄까지 합쳐 다 찬 것과는 다름: 그때는 '다시 추천'으로 추천 줄만 새로 바꿀 수 있음)
export function hasNoRoomForSuggestions(current: KeyMessage[]): boolean {
  return current.filter((item) => item.source === 'USER').length >= MAX_KEYWORDS;
}

// 새 목록에 추천 줄이 하나라도 있는지 — 없으면(엔진이 빈 목록을 줌 등) 저장하지 않음
// 저장하면 예전 추천 줄이 다 지워져서 (#146 승민 님)
export function hasSuggestion(items: KeyMessageItem[]): boolean {
  return items.some((item) => item.source === 'AUTO');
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
