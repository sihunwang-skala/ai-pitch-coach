// constants/presentationStrategy.ts — 제안 전략(발표 종류) 3가지의 이름·예시 (12/3 멘토링 뒤 결정)
// 새 제안 만들기·제안 정보 수정 창의 드롭다운과 리포트 '종합 평가'의 전략 탭이 같이 씀
// 필수 자료도 전략마다 다름 (pages/Documents/documentRows.ts requiredDocuments)
// 값은 백엔드 proposal/PresentationStrategy와 같아야 함
import type { PresentationStrategy } from '@/types/api';

export interface StrategyMeta {
  label: string; // 드롭다운 글자
  examples: string; // 어떤 발표인지 예시
}

export const STRATEGY_META: Record<PresentationStrategy, StrategyMeta> = {
  PERSUASIVE: { label: '공격적·설득형 발표', examples: '투자 피칭, 경쟁 PT, 수주 발표' },
  ENGAGEMENT: { label: '청중 참여형 발표', examples: '강의, 워크숍, 교육' },
  CORPORATE: { label: '기업 발표', examples: '실적 발표, 경영진 보고, 사업 설명' },
};

// 드롭다운 순서. 기업 발표(CORPORATE)는 12/3에 뺌 — 예전에 고른 제안은 수정 창에서 그 값만 보여 줌 (값은 서버에 그대로 남음)
export const STRATEGIES: PresentationStrategy[] = ['PERSUASIVE', 'ENGAGEMENT'];

// 드롭다운에 보일 선택지 — 고칠 제안이 빠진 전략(기업 발표)이면 그 값도 끼워 넣음 (안 그러면 칸이 빈 것처럼 보임)
export function strategyOptions(current: PresentationStrategy | ''): PresentationStrategy[] {
  return current === '' || STRATEGIES.includes(current) ? STRATEGIES : [...STRATEGIES, current];
}
