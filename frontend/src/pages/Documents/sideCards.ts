// pages/Documents/sideCards.ts — 제목 오른쪽 진행 칩과 오른쪽 카드(발표 조건 · 다음 단계)에 보일 글을 만드는 계산

// 분 → 화면 글. 예) 15 → '15분'
export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes == null) return '미정';
  return `${minutes}분`;
}

// 다음 단계 카드의 제목 문장
export function getNextStepTitle(hasSlides: boolean): string {
  if (hasSlides) return '자료와 키워드가 준비됐어요.';
  return '발표 자료를 먼저 올려 주세요.';
}

// 제목 오른쪽 진행 칩의 글. 예) '자료 2개 · 키워드 5개'
export function getProgressText(documentCount: number, keywordCount: number): string {
  return `자료 ${documentCount}개 · 키워드 ${keywordCount}개`;
}
