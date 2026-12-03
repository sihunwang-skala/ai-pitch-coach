// pages/Report/qaReportRules.ts — 질의응답 리포트 화면의 계산만 (화면 없이 테스트)
import type {
  QaAnswerItem,
  QaComingBack,
  QaEvaluatorCard,
  QaItemKind,
  QaQuestionSet,
  QaReport,
  QaReportHistoryItem,
  QaReportSummary,
  QaVerdict,
} from '@/types/api';
import { formatMonthDay, formatTime } from '@/utils/date';

// 요약 칸 순서 (Q&A 서버 안내: 맞음, 부분 맞음, 틀림, 모름. 피그마는 그 앞에 '전체 질문')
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

// Q&A 서버가 '내가 넣은 질문'에 붙이는 이유 (qa_lab/service/talks.py). 틀려서 다시 나오는 질문은 다른 문구
export const ADDED_REASON = '내가 추가한 질문';

// + 버튼 · 체크 칸의 상태
// added: 내가 [다음 회차에 넣기]로 넣음 — 더는 못 바꿈
// picked: 넣으려고 골라 둠 (아직 안 넣음, 다시 누르면 풀림) / none: 안 고름 (처음엔 모두 이것)
// 서버가 스스로 다시 내기로 한 질문(틀렸거나 부족했던 질문)은 added로 보지 않음 — 내가 넣은 게 아니라서 처음부터 체크로 보이면 헷갈림
export type QaPickState = 'added' | 'picked' | 'none';

// 화면이 들고 있는 고르기 상태
export interface QaPicks {
  picked: string[]; // + · 체크 칸으로 골라 둔 질문 (답하지 못한 질문 포함, 처음엔 없음)
  added: string[]; // 이 화면에서 [다음 회차에 넣기]로 넣은 질문 (서버 이유 문구가 달라도 넣은 것으로 보이게)
}

export const NO_PICKS: QaPicks = { picked: [], added: [] };

function has(list: string[], question: string): boolean {
  const key = squash(question);
  return list.some((item) => squash(item) === key);
}

function toggled(list: string[], question: string): string[] {
  const key = squash(question);
  return has(list, question) ? list.filter((item) => squash(item) !== key) : [...list, question];
}

function isUnanswered(report: QaReport, question: string): boolean {
  return has(
    report.unanswered.map((item) => item.question),
    question,
  );
}

// 내가 넣은 질문인지: 이 화면에서 넣었거나, 서버의 다음 질문에 '내가 추가한 질문'으로 있음
function isAdded(report: QaReport, picks: QaPicks, question: string): boolean {
  if (has(picks.added, question)) return true;
  const key = squash(question);
  return report.comingBack.next.some(
    (item) => item.reason === ADDED_REASON && squash(item.question) === key,
  );
}

// 그 질문의 + 버튼 · 체크 칸 상태
export function pickState(report: QaReport, picks: QaPicks, question: string): QaPickState {
  if (isAdded(report, picks, question)) return 'added';
  return has(picks.picked, question) ? 'picked' : 'none';
}

// + 버튼이나 체크 칸을 눌렀을 때: 고르기만 바꿈 (서버에는 [다음 회차에 넣기]를 눌러야 감). 이미 넣은 질문은 그대로
export function togglePick(report: QaReport, picks: QaPicks, question: string): QaPicks {
  if (isAdded(report, picks, question)) return picks;
  return { ...picks, picked: toggled(picks.picked, question) };
}

// [다음 회차에 넣기]가 성공한 뒤: 넣은 질문은 added로 옮기고 고르기는 비움
export function afterAdd(picks: QaPicks, questions: string[]): QaPicks {
  return { picked: [], added: [...picks.added, ...questions] };
}

// '답하지 못한 질문' 칸의 한 줄
export interface QaNextRow {
  question: string;
  sub: string; // 질문 아래 작은 글
  reason: string | null; // 오른쪽 칩 (답하지 못한 이유). +로 고른 줄은 없음
  state: QaPickState;
}

// 그 칸의 줄: 답하지 못한 질문 모두(처음엔 체크 안 됨) + 대화의 +로 고르거나 넣은 질문
// 넣은 질문은 이 화면에서 넣은 것 + 서버의 다음 질문에 '내가 추가한 질문'으로 있는 것 (리포트를 닫았다 열어도 줄이 남게)
// 넣고 나도 고른 줄은 그 자리에 넣은 상태로 남음 — 사라지면 넣은 게 아니라 바뀐 것처럼 보였음 (아래 '다시 나오는 질문' 칸에도 같이 보임)
export function nextRows(report: QaReport, picks: QaPicks): QaNextRow[] {
  const missed = report.unanswered.map((item) => {
    const state = pickState(report, picks, item.question);
    return {
      question: item.question,
      sub:
        state === 'added' ? `${kindLabel(item.kind)} · 다음 회차에 넣었어요` : kindLabel(item.kind),
      reason: item.reason,
      state,
    };
  });
  const savedAdded = report.comingBack.next
    .filter((item) => item.reason === ADDED_REASON)
    .map((item) => item.question);
  // 넣은 질문이 먼저 (넣기 전에도 고른 차례대로 앞에 있었음), 같은 질문은 한 번만 (띄어쓰기 차이는 같은 질문)
  const chosen = [...picks.added, ...savedAdded, ...picks.picked]
    .filter(
      (question, index, all) =>
        all.findIndex((item) => squash(item) === squash(question)) === index,
    )
    .filter((question) => !isUnanswered(report, question))
    .map((question) => {
      const state = pickState(report, picks, question);
      return {
        question,
        sub: state === 'added' ? '고른 질문 · 다음 회차에 넣었어요' : '고른 질문',
        reason: null,
        state,
      };
    });
  return [...missed, ...chosen];
}

// [다음 회차에 넣기]를 누르면 보낼 질문
export function questionsToAdd(rows: QaNextRow[]): string[] {
  return rows.filter((row) => row.state === 'picked').map((row) => row.question);
}

// 칸 제목의 수: +·체크로 고르거나 넣은 질문만 셈 (처음엔 0, 답하지 못한 질문이라고 저절로 세지 않음 — 12/3 인서 님)
export function pickedCount(rows: QaNextRow[]): number {
  return rows.filter((row) => row.state !== 'none').length;
}

// '다음 연습에 다시 나오는 질문' 칸을 보여 줄지: 내가 넣은 질문이 있을 때만 (그때는 서버가 고른 질문도 같이 보임)
// hasAddedNow: 이 화면에서 방금 넣었는지 — 서버 문구가 달라져도 넣은 직후에는 보이게
export function showsComingBack(comingBack: QaComingBack, hasAddedNow: boolean): boolean {
  if (comingBack.next.length === 0) return false;
  return hasAddedNow || comingBack.next.some((item) => item.reason === ADDED_REASON);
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

// 질문 묶음의 대화 시간 (피그마 '대화 3:09'): Q&A가 잰 시간(질문을 읽기 시작해서 마지막 답이 끝날 때까지, #196).
// 그 칸이 없는 리포트는 답한 시간의 합. 하나도 모르면 null
export function setDuration(set: QaQuestionSet): number | null {
  if (set.talkSeconds != null) return set.talkSeconds;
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

// 이번 질의응답 전체의 '전체 질문' = 답한 질문 수 (꼬리질문·끼어들기 포함, 판정 칸 넷의 합과 같음).
// 서버가 답한 수를 안 주면 판정 수를 더함
export function totalQuestions(summary: QaReportSummary): number {
  return summary.answers ?? verdictCounts(summary).reduce((sum, { count }) => sum + count, 0);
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

// 연습 고르기 한 줄 — 발표 리포트의 회차 고르기처럼 '몇 회차 · 언제'만 (예 '3회차 · 12.02 16:21').
// '마지막 연습'·'연습' 같은 말은 안 붙임. round는 이 제안에서 몇 번째 연습인지 (백엔드가 줌, 없으면 목록 순서로 셈)
export function practiceOptionText(item: QaReportHistoryItem, fallbackRound: number): string {
  const round = item.round ?? fallbackRound;
  return `${round}회차 · ${formatMonthDay(item.practicedAt)} ${formatTime(item.practicedAt)}`;
}

// 종료 직후 연 리포트(발표 번호·연습 번호)가 목록의 어느 줄인지. 목록에 발표 번호가 없거나 못 찾으면 null
export function findPracticeItem(
  history: QaReportHistoryItem[],
  talkId: string,
  practice: number,
): QaReportHistoryItem | null {
  return history.find((item) => item.talkId === talkId && item.practice === practice) ?? null;
}

// 종료 직후 연 리포트가 지금 서버의 마지막 연습인지 — 맞으면 다음 회차 질문을 고를 수 있음
// (백엔드 next-round는 마지막으로 끝난 발표에 넣음). 끝난 시각을 둘 다 알면 시각까지 같아야 함
export function isSamePractice(target: QaReport, latest: QaReport | null | undefined): boolean {
  if (latest == null || latest.practice !== target.practice) return false;
  if (target.practicedAt != null && latest.practicedAt != null) {
    return target.practicedAt === latest.practicedAt;
  }
  return true;
}
