// pages/Documents/sideCards.ts — 오른쪽 카드(발표 조건 · 다음 단계)에 보일 글을 만드는 계산
import { joinWithParticle } from './documentRows';

// 분 → 화면 글. 예) 15 → '15분'
export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes == null) return '미정';
  return `${minutes}분`;
}

// 다음 단계 카드의 제목 문장. missing = 스크립트 초안에 빠진 자료 (getMissingDocuments)
export function getNextStepTitle(missing: string[]): string {
  if (missing.length === 0) return '자료와 키워드가 준비됐어요.';
  return `${joinWithParticle(missing)} 먼저 올려 주세요.`;
}
