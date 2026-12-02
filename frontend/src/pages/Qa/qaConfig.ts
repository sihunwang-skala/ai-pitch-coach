// pages/Qa/qaConfig.ts — 질의응답 연습에서 정해 둔 값

export interface Evaluator {
  key: string; // 서버가 '지금 누가 묻는지' 알려 줄 때 쓸 값 (칸 이름은 아직 미정 — types/qa.ts의 evaluator)
  name: string;
}

// 따로 고르지 않음. 발표 내용과 관련 있는 위원이 알아서 질문함 (누가 물을지는 음성 쪽이 정함)
// 위원 6명과 key는 Q&A 서버와 같음 (ai/qa-lab/docs/QA_REPORT_API.md, 12/1)
export const EVALUATORS: Evaluator[] = [
  { key: 'business', name: '사업·관리 평가위원' },
  { key: 'tech', name: '기술 평가위원' },
  { key: 'security', name: '보안·법규 평가위원' },
  { key: 'price', name: '가격·구매 평가위원' },
  { key: 'people', name: '인력·지원 평가위원' },
  { key: 'external', name: '외부 자문 평가위원' },
];

// 이름표에 적는 짧은 이름 ('평가위원'을 뺀 것)
export function getShortName(evaluator: Evaluator): string {
  return evaluator.name.replace(' 평가위원', '');
}

export const COUNTDOWN_SEC = 3; // 연습 시작하기를 누른 뒤 세는 시간

// 연습 시간(분). 제안을 만들 때 10·20·30분 중에서 고름 (11/24) → 제안 상세의 qaMinutes
// 제안에 질의응답 시간이 없거나(옛 제안) 제안을 아직 불러오는 중이면 이 값을 씀
export const DEFAULT_PRACTICE_MIN = 20;

// 제안에 정한 질의응답 시간(분). 없으면 DEFAULT_PRACTICE_MIN
export function getPracticeMin(qaMinutes: number | null | undefined): number {
  return qaMinutes ?? DEFAULT_PRACTICE_MIN;
}
