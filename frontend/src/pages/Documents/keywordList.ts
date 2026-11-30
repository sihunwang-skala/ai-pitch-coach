// pages/Documents/keywordList.ts — '2. 핵심 키워드 정리' 카드의 계산
// 서버는 목록을 통째로 받음 (PUT …/key-messages, 본문 { messages: [{ text, slide }] })
// → 하나를 더하거나 지울 때마다, 지금 목록에서 '바뀐 뒤의 전체 목록'을 만들어 보냄. id·source는 보내지 않음
// 같은 방식의 본보기: pages/Qa/myQuestionList.ts
import type { KeyMessage, KeyMessageSource } from '@/types/api';

type KeywordToSave = { text: string; slide: number | null };

// 줄 왼쪽 칩의 글과 모양 (모양 이름은 cards.module.css의 .recommend · .user)
export interface SourceChip {
  text: string;
  tone: 'recommend' | 'user';
}

// 키워드 하나를 '맨 앞'에 더한 새 목록 (피그마: 직접 추가한 줄이 맨 위)
export function withAdded(current: KeyMessage[], text: string): KeywordToSave[] {
  const items = current.map((item) => ({ text: item.text, slide: item.slide }));
  return [{ text, slide: null }, ...items];
}

// id가 같은 키워드를 뺀 새 목록
export function withRemoved(current: KeyMessage[], id: number): KeywordToSave[] {
  return current
    .filter((item) => item.id !== id)
    .map((item) => ({ text: item.text, slide: item.slide }));
}

// 어디서 온 키워드인지 → 칩의 글과 모양
export function getSourceChip(source: KeyMessageSource): SourceChip {
  if (source === 'AUTO') return { text: '✦ 추천', tone: 'recommend' };
  return { text: '직접 추가', tone: 'user' };
}
