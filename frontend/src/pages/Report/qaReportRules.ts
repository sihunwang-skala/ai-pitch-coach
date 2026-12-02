// pages/Report/qaReportRules.ts — 질의응답 리포트 화면의 계산만 (화면 없이 테스트)
import type {
  QaAnswerItem,
  QaComingBack,
  QaEvaluatorCard,
  QaItemKind,
  QaNextRoundRequest,
  QaQuestionSet,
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

// ── 화면 표시 (피그마 v5 '리포트 · 질의응답 리포트') ──

// 칩·글자 색 묶음: good 초록 · warn 주황 · bad 빨강 · neutral 회색
export type QaTone = 'good' | 'warn' | 'bad' | 'neutral';

// 답 판정 칩 색 (채점 전·평가 실패는 회색)
export function verdictTone(verdict: QaVerdict | null): QaTone {
  if (verdict === '맞음') return 'good';
  if (verdict === '부분 맞음') return 'warn';
  if (verdict === '틀림') return 'bad';
  return 'neutral';
}

// 요약 칸의 큰 숫자 색 — 피그마: 모름도 주황 (몰랐던 답은 다시 연습할 것이라)
export function verdictCountTone(verdict: QaVerdict): QaTone {
  return verdict === '모름' ? 'warn' : verdictTone(verdict);
}

// 평균 답변 시간이 이 초를 넘으면 주황 (질문 하나에 30초 안쪽으로 답하는 게 보통 권하는 길이)
export const LONG_ANSWER_SEC = 30;

// 위원 카드 오른쪽 판정: 잘 받아냄 · 흔들림 · 막힘 · 평가하지 못함
export function evaluatorTone(verdict: string): QaTone {
  if (verdict === '잘 받아냄') return 'good';
  if (verdict === '흔들림') return 'warn';
  if (verdict === '막힘') return 'bad';
  return 'neutral';
}

// 질문 묶음 상태: 충분 · 보통 · 약함 · 답변 없음 · 평가하지 못함
export function setStatusTone(status: string): QaTone {
  if (status === '충분') return 'good';
  if (status === '약함') return 'warn';
  if (status === '답변 없음') return 'bad';
  return 'neutral';
}

// 위원 key → 두 글자 표시 (피그마 카드 왼쪽 동그라미). 모르는 위원은 이름 앞 두 글자
const EVALUATOR_BADGES: Record<string, string> = {
  business: '사업',
  tech: '기술',
  security: '보안',
  price: '가격',
  people: '인력',
  external: '외부',
};

export function evaluatorBadge(key: string, name: string): string {
  return EVALUATOR_BADGES[key] ?? name.slice(0, 2);
}

// 답한 시간 '분:초' (예 38 → '0:38', 189 → '3:09'). 모르면 null
export function formatAnswerTime(sec: number | null): string | null {
  if (sec === null || !Number.isFinite(sec) || sec < 0) return null;
  const total = Math.round(sec);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}

// 질문 묶음의 대화 시간 = 답한 시간의 합 (피그마 '대화 3:09'). 하나도 모르면 null
export function setDuration(set: QaQuestionSet): number | null {
  const times = set.items.map((item) => item.seconds).filter((sec): sec is number => sec !== null);
  return times.length === 0 ? null : times.reduce((sum, sec) => sum + sec, 0);
}

// 묶음의 첫 질문 (목록 줄 제목). 위원이 처음 물은 질문, 없으면 첫 줄
export function firstQuestion(set: QaQuestionSet): QaAnswerItem | null {
  return set.items.find((item) => item.kind === 'question') ?? set.items[0] ?? null;
}

// 목록 줄 아래 'ㄴ 꼬리질문 2건 · 끼어들기 1건'과 판정 점 — 첫 질문을 뺀 줄들. 없으면 null
export function followupSummary(
  set: QaQuestionSet,
): { text: string; items: QaAnswerItem[] } | null {
  const first = firstQuestion(set);
  const rest = set.items.filter((item) => item !== first);
  if (rest.length === 0) return null;
  const followups = rest.filter((item) => item.kind === 'followup').length;
  const interjections = rest.filter((item) => item.kind === 'interjection').length;
  const parts = [
    ...(followups > 0 ? [`꼬리질문 ${followups}건`] : []),
    ...(interjections > 0 ? [`끼어들기 ${interjections}건`] : []),
  ];
  return { text: parts.join(' · '), items: rest };
}

// 위원 카드의 '질문 2개 · 꼬리질문 3건 · 끼어들기 1건' (0건은 뺌)
export function evaluatorCountsText(card: QaEvaluatorCard): string {
  return [
    `질문 ${card.questions ?? 0}개`,
    ...(card.followups ? [`꼬리질문 ${card.followups}건`] : []),
    ...(card.interjections ? [`끼어들기 ${card.interjections}건`] : []),
  ].join(' · ');
}

// 이번 질의응답 전체 옆 '답변 18개 (첫 답변 8 · 꼬리질문 9 · 끼어들기 1)'
export function totalsText(summary: QaReportSummary): string {
  const detail = [
    `첫 답변 ${summary.first ?? 0}`,
    `꼬리질문 ${summary.followups ?? 0}`,
    `끼어들기 ${summary.interjections ?? 0}`,
  ].join(' · ');
  return `답변 ${summary.answers ?? 0}개 (${detail})`;
}

// 대화 속 한 줄의 머리글과 색
// - 첫 질문: '보안·법규 평가위원 · 질문 · 다시 나온 질문' (회색)
// - 꼬리질문: '꼬리질문 1'(주황) · '꼬리질문 2'부터 빨강 (깊이 물을수록 압박이 커짐, 피그마)
// - 끼어들기: '기술 평가위원 · 끼어든 질문' (빨강)
export function itemHeading(
  set: QaQuestionSet,
  item: QaAnswerItem,
  evaluator: string,
): { text: string; tone: QaTone } {
  const marks = [...(item.review ? ['다시 나온 질문'] : []), ...(item.mine ? ['내 질문'] : [])];
  if (item.kind === 'interjection') {
    return { text: [evaluator, '끼어든 질문', ...marks].join(' · '), tone: 'bad' };
  }
  if (item.kind === 'followup') {
    const depth = set.items.filter((other) => other.kind === 'followup').indexOf(item) + 1;
    return { text: [`꼬리질문 ${depth}`, ...marks].join(' · '), tone: depth >= 2 ? 'bad' : 'warn' };
  }
  return { text: [evaluator, '질문', ...marks].join(' · '), tone: 'neutral' };
}

// 목록 줄의 위원 이름 뒤 표시 (다시 나온 질문 · 내 질문)
export function setMarks(set: QaQuestionSet): string[] {
  const first = firstQuestion(set);
  return [...(first?.review ? ['다시 나온 질문'] : []), ...(first?.mine ? ['내 질문'] : [])];
}

// 묻지 못한 질문의 종류 이름
export function kindLabel(kind: QaItemKind): string {
  if (kind === 'followup') return '꼬리질문';
  if (kind === 'interjection') return '끼어들기';
  return '질문';
}

// 판정 칩을 눌러 펼칠 내용이 있나 (잘한 점 · 아쉬운 점 · 예시 답)
export function hasFeedback(item: QaAnswerItem): boolean {
  return [item.good, item.improve, item.betterAnswer].some((text) => (text ?? '').trim() !== '');
}
