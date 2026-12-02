// pages/Report/qaReportRules.ts — 질의응답 리포트 화면의 계산만 (화면 없이 테스트)
import type {
  QaComingBack,
  QaNextRoundRequest,
  QaReport,
  QaReportSummary,
  QaVerdict,
} from '@/types/api';

// 요약 칸 순서 (Q&A 서버 안내: 맞음, 부분 맞음, 틀림, 모름 + 평균 답변 시간)
export const VERDICT_ORDER: QaVerdict[] = ['맞음', '부분 맞음', '틀림', '모름'];

// 판정별 답 수. 서버가 안 준 판정은 0
export function verdictCounts(summary: QaReportSummary): { verdict: QaVerdict; count: number }[] {
  return VERDICT_ORDER.map((verdict) => ({ verdict, count: summary.verdicts[verdict] ?? 0 }));
}

// 질문 묶음의 위원 key → 이름. 위원 카드에 없는 key면 'AI 평가위원' (Q&A 서버 안내와 같음)
export function evaluatorName(report: QaReport, key: string): string {
  return report.evaluators.find((evaluator) => evaluator.key === key)?.name ?? 'AI 평가위원';
}

// 그 질문이 다음 연습에 나오는지 (+ 버튼을 눌렀거나 틀려서 다시 나옴). 띄어쓰기 차이는 같은 질문으로 봄 (서버도 공백을 하나로 줄임)
export function isComingNext(comingBack: QaComingBack, question: string): boolean {
  const key = squash(question);
  return comingBack.next.some((item) => squash(item.question) === key);
}

// + 버튼을 누를 때 보낼 값: 다음에 안 나오면 넣고, 이미 나오면 뺌
export function toggleNextRound(comingBack: QaComingBack, question: string): QaNextRoundRequest {
  return isComingNext(comingBack, question)
    ? { add: [], remove: [question] }
    : { add: [question], remove: [] };
}

function squash(text: string): string {
  return text.split(/\s+/).filter(Boolean).join(' ');
}
