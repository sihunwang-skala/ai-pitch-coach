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

// 서버에 있는 목록을 읽었는지 — ready일 때만 추천·추가·삭제를 저장함
// 읽기 전·실패한 채로 저장하면 빈 목록에서 만든 새 목록을 통째로 보내 서버의 키워드가 지워짐 (#372 지원 님)
// 다시 받기가 실패하면 React Query는 예전 data를 두지만 status가 error라 failed — 다시 불러오기 전에는 저장하지 않음
export type KeywordList =
  | { state: 'loading' }
  | { state: 'failed' }
  | { state: 'ready'; items: KeyMessage[] };

export function toKeywordList(query: {
  status: 'pending' | 'error' | 'success';
  data: KeyMessage[] | undefined;
}): KeywordList {
  if (query.status === 'error') return { state: 'failed' };
  if (query.status === 'success' && query.data !== undefined) {
    return { state: 'ready', items: query.data };
  }
  return { state: 'loading' };
}

// 저장할 새 목록 — 목록을 읽은 뒤에만 지금 목록으로 만들고, 읽기 전·실패면 null (저장하지 않음)
export function nextKeywordSave<T>(
  list: KeywordList,
  build: (current: KeyMessage[]) => T,
): T | null {
  if (list.state !== 'ready') return null;
  return build(list.items);
}

// 키워드 하나를 '맨 앞'에 더한 새 목록 (피그마: 직접 추가한 줄이 맨 위)
export function withAdded(current: KeyMessage[], text: string): KeyMessageItem[] {
  return [{ text, source: 'USER', why: null, slide: null }, ...current.map(toItem)];
}

// AI 추천을 받은 뒤 어떻게 할지
// - save: 저장할 새 목록 (지금 줄은 직접 추가·추천 모두 그대로 두고, 새 추천만 맨 아래에 덧붙임)
// - empty: 엔진이 후보를 하나도 안 줌 → 저장하지 않음
// - nothingNew: 후보는 왔지만 다 이미 있는 글이거나 자리가 없음 → 저장하지 않음 (목록 그대로)
export type SuggestionOutcome =
  | { kind: 'save'; items: KeyMessageItem[] }
  | { kind: 'empty' }
  | { kind: 'nothingNew' };

// 엔진이 후보를 안 줬을 때 / 줬지만 새로 넣을 게 없을 때 보여 줄 문장
export const NO_SUGGESTION_TEXT = '자료에서 추천할 키워드를 찾지 못했어요';
export const NOTHING_NEW_SUGGESTION_TEXT = '새로 추천할 키워드가 없어요';

// AI 추천(다시 추천 포함)을 받은 뒤의 결과 — 예전 줄은 하나도 지우지 않고 새 추천만 덧붙임
// 이미 있는 글(직접 추가·추천 모두)과 같은 추천은 빼고, 서버 최대 개수(MAX_KEYWORDS)까지만 담음
// 엔진 추천 글·근거는 길이가 정해져 있지 않아서 서버 최대 글자 수(글 MAX_KEYWORD_LENGTH, 근거 MAX_WHY_LENGTH)로 자름
// — 넘으면 저장이 400 (#146 승민 님)
export function withSuggestions(
  current: KeyMessage[],
  suggestions: KeyMessageSuggestion[],
): SuggestionOutcome {
  const candidates = suggestions
    .map(({ text, why, slide }) => ({
      text: text.trim().slice(0, MAX_KEYWORD_LENGTH).trim(),
      why,
      slide,
    }))
    .filter((candidate) => candidate.text !== '');
  if (candidates.length === 0) return { kind: 'empty' };

  const currentItems = current.map(toItem);
  const taken = new Set(currentItems.map((item) => item.text.trim()));
  const room = MAX_KEYWORDS - currentItems.length;
  const added: KeyMessageItem[] = [];
  for (const { text, why, slide } of candidates) {
    if (added.length >= room) break;
    if (taken.has(text)) continue;
    taken.add(text);
    added.push({
      text,
      source: 'AUTO',
      why: why === null ? null : why.slice(0, MAX_WHY_LENGTH),
      slide,
    });
  }
  if (added.length === 0) return { kind: 'nothingNew' };
  return { kind: 'save', items: [...currentItems, ...added] };
}

// 목록이 다 찼는지 — 추천은 덧붙이기만 해서, 다 찼으면 추천이 들어갈 자리가 없음
export function hasNoRoomForSuggestions(current: KeyMessage[]): boolean {
  return current.length >= MAX_KEYWORDS;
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
