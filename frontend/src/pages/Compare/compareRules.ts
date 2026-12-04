// pages/Compare/compareRules.ts — 회차 비교 v4의 계산 규칙 (고른 두 회차의 차이 · 목표 판정 · 그래프 자리)
// 화면 모양(컴포넌트)과 나눠 둠: 서버는 회차마다 숫자만 주고, 어느 두 회차를 비교할지는 화면에서 고르기 때문
import type { CompareQa, CompareRound, CompareTargets } from '@/types/api';

// ───────────── 비교할 두 회차 고르기 ─────────────

export interface ComparePair {
  from: CompareRound; // 앞 회차 (회색)
  to: CompareRound; // 뒤 회차 (진한 색)
}

// 빠른 비교: 첫 회차와 / 직전 회차와
export type QuickMode = 'FIRST' | 'PREVIOUS';

// 고른 회차 번호(없으면 기본값)로 두 회차를 정함. rounds는 회차 순, 2개 이상
// 기본은 첫 회차 vs 마지막 회차. 앞 회차는 항상 뒤 회차보다 앞이어야 해서, 어긋나면 뒤 회차의 직전 회차로 맞춤
export function pickPair(
  rounds: CompareRound[],
  fromId: number | null,
  toId: number | null,
): ComparePair {
  const foundTo = rounds.findIndex((round) => round.attemptId === toId);
  const toIndex = foundTo >= 1 ? foundTo : rounds.length - 1;
  const foundFrom = rounds.findIndex((round) => round.attemptId === fromId);
  let fromIndex = foundFrom === -1 ? 0 : foundFrom;
  if (fromIndex >= toIndex) fromIndex = toIndex - 1;
  return { from: rounds[fromIndex], to: rounds[toIndex] };
}

// 빠른 비교 버튼을 눌렀을 때의 앞 회차
export function quickFrom(rounds: CompareRound[], to: CompareRound, mode: QuickMode): CompareRound {
  if (mode === 'FIRST') return rounds[0];
  return rounds[rounds.indexOf(to) - 1] ?? rounds[0];
}

// 지금 두 회차가 어느 빠른 비교와 같은지 (둘 다 아니면 null → 버튼이 둘 다 꺼짐). 회차가 2개면 '첫 회차와'
export function activeQuick(rounds: CompareRound[], pair: ComparePair): QuickMode | null {
  if (pair.from === rounds[0]) return 'FIRST';
  if (pair.from === rounds[rounds.indexOf(pair.to) - 1]) return 'PREVIOUS';
  return null;
}

// ───────────── 글자 만들기 ─────────────

export type DeltaTone = 'good' | 'bad' | 'same';

// 변화 칩 하나 (예 '+9점' 초록, '−2:20' 초록, '변화 없음' 회색)
export interface DeltaChip {
  text: string;
  tone: DeltaTone;
}

const MINUS = '−'; // 피그마와 같은 긴 빼기 기호
const SAME: DeltaChip = { text: '변화 없음', tone: 'same' };

// 5 → '+5', -5 → '−5'
export function signed(value: number): string {
  if (value === 0) return '0';
  return `${value > 0 ? '+' : MINUS}${Math.abs(value)}`;
}

// 차이 → 칩. higherIsBetter면 늘어난 게 좋은 것
function deltaChip(diff: number, unit: string, higherIsBetter: boolean): DeltaChip {
  if (diff === 0) return SAME;
  return { text: `${signed(diff)}${unit}`, tone: diff > 0 === higherIsBetter ? 'good' : 'bad' };
}

// 0.553 → 55
export function toPercent(ratio: number): number {
  return Math.round(ratio * 100);
}

// 1120 → '18:40' (분은 앞에 0을 붙이지 않음)
export function formatMinSec(totalSec: number): string {
  const sec = Math.round(Math.abs(totalSec));
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
}

// ───────────── 발표 점수 ─────────────

function sameScoreStandard(from: CompareRound, to: CompareRound): boolean {
  return Boolean(from.rubricVersion) && from.rubricVersion === to.rubricVersion;
}

export function sameTotalBasis(from: CompareRound, to: CompareRound): boolean {
  const items = from.totalItems;
  return (
    sameScoreStandard(from, to) &&
    Boolean(items?.length) &&
    items.length === to.totalItems?.length &&
    items.every((item, index) => item === to.totalItems[index])
  );
}

// 두 회차 모두 총점은 있는데 채점 기준·총점 항목이 달라 바로 견줄 수 없음
// → 화살표 없이 두 점수를 나란히 두고 '채점 기준 다름' 칩을 붙임 (#420 지원 님: 100 → 88이 떨어진 것으로 읽히지 않게)
export function scoreBasisChanged(pair: ComparePair): boolean {
  return (
    pair.from.total100 !== null && pair.to.total100 !== null && !sameTotalBasis(pair.from, pair.to)
  );
}

export function scoreDelta(pair: ComparePair): DeltaChip | null {
  if (
    pair.from.total100 === null ||
    pair.to.total100 === null ||
    !sameTotalBasis(pair.from, pair.to)
  )
    return null;
  return deltaChip(pair.to.total100 - pair.from.total100, '점', true);
}

export interface ItemScoreRow {
  key: string;
  label: string;
  from: number | null;
  to: number | null;
  delta: { text: string; tone: DeltaTone } | null; // 예 '+8'. 둘 중 하나라도 없으면 null
}

// 항목 점수 줄 — 뒤 회차의 항목을 기준으로 앞 회차의 같은 항목을 짝지음
export function itemScoreRows(pair: ComparePair): ItemScoreRow[] {
  const comparable = sameScoreStandard(pair.from, pair.to);
  return pair.to.items.map((item) => {
    const from = pair.from.items.find((other) => other.key === item.key)?.score100 ?? null;
    const diff =
      !comparable || from === null || item.score100 === null ? null : item.score100 - from;
    return {
      key: item.key,
      label: item.label,
      from,
      to: item.score100,
      delta:
        diff === null
          ? null
          : { text: signed(diff), tone: diff === 0 ? 'same' : diff > 0 ? 'good' : 'bad' },
    };
  });
}

// 꺾은선 세로 눈금 3개 [위, 가운데, 아래] — 점수를 10점 단위로 감쌈 (69~78 → 80 · 70 · 60)
export function scoreTicks(rounds: CompareRound[]): [number, number, number] {
  const scores = rounds.flatMap((round) => (round.total100 === null ? [] : [round.total100]));
  if (scores.length === 0) return [100, 50, 0];
  const low = Math.floor(Math.min(...scores) / 10) * 10;
  let high = Math.ceil(Math.max(...scores) / 10) * 10;
  if (high === low) high = low + 10; // 점수가 딱 70 하나뿐일 때 등
  return [high, (high + low) / 2, low];
}

// 가장 높은 점수의 회차 (★ 표시). 같은 점수면 나중 회차
export function bestRound(rounds: CompareRound[]): CompareRound | null {
  const scored = rounds.filter((round) => round.total100 !== null);
  if (!scored.length || !scored.every((round) => sameTotalBasis(round, scored[0]))) return null;
  return scored.reduce<CompareRound | null>((best, round) => {
    if (round.total100 === null) return best;
    return best === null || best.total100 === null || round.total100 >= best.total100
      ? round
      : best;
  }, null);
}

// 꺾은선의 점 하나 (index = 회차 순서)
interface ScorePoint {
  index: number;
  score: number;
}

// 꺾은선 한 토막 — 점수가 있는 회차를 빠짐없이 이음 (선이 끊기지 않게, 12/4 QA 16)
// comparable: 이웃한 두 점이 같은 채점 기준·총점 항목이면 true(실선), 아니면 false(점선 — 점수를 바로 견줄 수 없음)
export interface ScoreSegment {
  points: ScorePoint[];
  comparable: boolean;
}

// 점수가 있는 회차를 차례로 이음. 점수 없는 회차는 건너뛰고 앞뒤 점을 바로 이음
// 기준이 같은 이웃끼리는 한 토막(실선)으로 묶고, 기준이 바뀌는 곳은 두 점짜리 점선 토막으로 나눔
export function scoreSegments(rounds: CompareRound[]): ScoreSegment[] {
  const scored = rounds.flatMap((round, index) =>
    round.total100 === null ? [] : [{ round, point: { index, score: round.total100 } }],
  );
  const segments: ScoreSegment[] = [];
  for (let i = 1; i < scored.length; i++) {
    const prev = scored[i - 1];
    const cur = scored[i];
    const comparable = sameTotalBasis(prev.round, cur.round);
    const last = segments.at(-1);
    if (comparable && last?.comparable === true) {
      last.points.push(cur.point);
    } else {
      segments.push({ points: [prev.point, cur.point], comparable });
    }
  }
  return segments;
}

// ───────────── 발표 시간 ─────────────

const TIME_LIMIT_AT = 37.5; // 막대에서 제한 시간이 놓이는 자리(%) — 피그마 277.5 / 740
const TIME_OVER_SPAN_SEC = 300; // 제한 시간 뒤 막대 끝까지가 나타내는 시간 (5분). 더 넘으면 끝에 붙음

// 발표 시간 → 막대 위 자리(0~100%). 제한 시간까지는 왼쪽 칸에, 넘은 만큼은 오른쪽 칸에 비례해 놓음
export function timePosition(durationSec: number, limitMinutes: number): number {
  const limitSec = limitMinutes * 60;
  if (durationSec <= limitSec) return (durationSec / limitSec) * TIME_LIMIT_AT;
  const over = Math.min(durationSec - limitSec, TIME_OVER_SPAN_SEC);
  return TIME_LIMIT_AT + (over / TIME_OVER_SPAN_SEC) * (100 - TIME_LIMIT_AT);
}

export interface TimeCompare {
  fromText: string; // '18:40'. 못 잰 회차는 '–'
  toText: string;
  delta: DeltaChip | null; // 예 '−2:20'. 한 회차라도 못 쟀으면 null
  limitMinutes: number | null;
  // 아래는 제한 시간을 정했을 때만
  fromAt: number | null; // 막대 위 자리(%). 못 잰 회차는 null → 그 점은 안 그림
  toAt: number | null;
  toOver: boolean; // 뒤 회차가 제한 시간을 넘었는지
  status: { text: string; tone: 'bad' | 'done' } | null; // '15분보다 1:20 김' / '15분 이내'. 두 회차 다 잰 때만
}

// 못 잰 값은 '–' (회차가 1개일 때 칸과 같음)
const NO_VALUE = '–';

// 한 회차만 못 쟀으면 칸은 남기고 그 회차만 '–'. 두 회차 다 못 쟀을 때만 null → 칸을 뺌
export function timeCompare(pair: ComparePair, limitMinutes: number | null): TimeCompare | null {
  const from = pair.from.durationSec;
  const to = pair.to.durationSec;
  if (from === null && to === null) return null;
  const limitSec = limitMinutes === null ? null : limitMinutes * 60;
  // 좋아졌는지: 제한 시간에 가까워졌는지(넘은 시간이 줄었는지)로 봄. 둘 다 제한 안이면 판단하지 않음
  const overOf = (sec: number | null) =>
    sec === null || limitSec === null ? 0 : Math.max(0, sec - limitSec);
  const overFrom = overOf(from);
  const overTo = overOf(to);
  const both = from !== null && to !== null;
  let delta: DeltaChip | null = null;
  if (both) {
    const diff = to - from;
    const tone: DeltaTone = overTo < overFrom ? 'good' : overTo > overFrom ? 'bad' : 'same';
    delta = diff === 0 ? SAME : { text: `${diff > 0 ? '+' : MINUS}${formatMinSec(diff)}`, tone };
  }
  const text = (sec: number | null) => (sec === null ? NO_VALUE : formatMinSec(sec));

  const base = { fromText: text(from), toText: text(to), delta, limitMinutes };
  if (limitMinutes === null || limitSec === null) {
    return { ...base, fromAt: null, toAt: null, toOver: false, status: null };
  }
  const at = (sec: number | null) => (sec === null ? null : timePosition(sec, limitMinutes));
  return {
    ...base,
    fromAt: at(from),
    toAt: at(to),
    toOver: overTo > 0,
    status: !both
      ? null
      : overTo > 0
        ? { text: `${limitMinutes}분보다 ${formatMinSec(overTo)} 김`, tone: 'bad' }
        : { text: `${limitMinutes}분 이내`, tone: 'done' },
  };
}

// ───────────── 군말 ─────────────

const FILLER_WORDS_SHOWN = 3;

export interface FillerWordRow {
  word: string;
  from: number | null; // 군말을 못 잰 회차는 null → '–회'
  to: number | null;
  fromWidth: number; // 막대 길이(0~100%) — 두 회차를 통틀어 가장 많이 나온 횟수가 100
  toWidth: number;
}

export interface FillerCompare {
  from: number | null; // 못 잰 회차는 null → '–회'
  to: number | null;
  delta: DeltaChip | null; // 예 '−17회'. 한 회차라도 못 쟀으면 null
  words: FillerWordRow[];
}

export function fillerCompare(pair: ComparePair): FillerCompare | null {
  const from = pair.from.fillerCount;
  const to = pair.to.fillerCount;
  if (from === null && to === null) return null;

  const count = (round: CompareRound, word: string) =>
    round.fillerCount === null
      ? null
      : (round.fillerWords.find((entry) => entry.word === word)?.count ?? 0);
  // 뒤 회차에 나온 말부터 서버가 준 순서대로 3개 (앞 회차에만 나온 말은 그 뒤)
  const names = [...new Set([...pair.to.fillerWords, ...pair.from.fillerWords].map((w) => w.word))];
  const rows = names
    .slice(0, FILLER_WORDS_SHOWN)
    .map((word) => ({ word, from: count(pair.from, word), to: count(pair.to, word) }));
  const max = Math.max(1, ...rows.flatMap((row) => [row.from ?? 0, row.to ?? 0]));

  return {
    from,
    to,
    delta: from === null || to === null ? null : deltaChip(to - from, '회', false),
    words: rows.map((row) => ({
      ...row,
      fromWidth: ((row.from ?? 0) / max) * 100,
      toWidth: ((row.to ?? 0) / max) * 100,
    })),
  };
}

// ───────────── 시선 유지 ─────────────

// 목표 판정 칩: 달성했으면 '달성', 아니면 '목표까지 6%p'
export type GoalChip = { text: string; tone: 'done' | 'bad' };

function goalChip(percent: number, targetPercent: number, higherIsBetter: boolean): GoalChip {
  const reached = higherIsBetter ? percent >= targetPercent : percent <= targetPercent;
  if (reached) return { text: '달성', tone: 'done' };
  return { text: `목표까지 ${Math.abs(targetPercent - percent)}%p`, tone: 'bad' };
}

export interface GazeCompare {
  from: number | null; // %. 못 잰 회차는 null → 빈 고리와 '–'
  to: number | null;
  delta: DeltaChip | null; // 예 '+13%p'. 한 회차라도 못 쟀으면 null
  targetText: string; // '목표 60% 이상'
  goal: GoalChip | null; // 두 회차 다 잰 때만
}

export function gazeCompare(pair: ComparePair, targetRatio: number): GazeCompare | null {
  if (pair.from.gazeRatio === null && pair.to.gazeRatio === null) return null;
  const from = pair.from.gazeRatio === null ? null : toPercent(pair.from.gazeRatio);
  const to = pair.to.gazeRatio === null ? null : toPercent(pair.to.gazeRatio);
  const target = toPercent(targetRatio);
  const both = from !== null && to !== null;
  return {
    from,
    to,
    delta: both ? deltaChip(to - from, '%p', true) : null,
    targetText: `목표 ${target}% 이상`,
    goal: both ? goalChip(to, target, true) : null,
  };
}

// ───────────── 핵심 키워드 ─────────────

export interface KeywordRow {
  text: string;
  from: boolean | null; // 앞 회차에 없던 키워드거나 키워드를 못 잰 회차면 null
  to: boolean | null;
}

export interface KeywordCompare {
  rows: KeywordRow[];
  fromText: string; // '3/5'. 못 잰 회차는 '–'
  toText: string;
  delta: DeltaChip | null; // 예 '+1개'. 한 회차라도 못 쟀으면 null
  missed: string[]; // 뒤 회차에서 빠뜨린 키워드
}

function deliveredCount(keywords: { delivered: boolean }[]): number {
  return keywords.filter((keyword) => keyword.delivered).length;
}

function keywordText(keywords: { delivered: boolean }[] | null): string {
  return keywords === null ? NO_VALUE : `${deliveredCount(keywords)}/${keywords.length}`;
}

export function keywordCompare(pair: ComparePair): KeywordCompare | null {
  const fromKeywords = pair.from.keywords;
  const toKeywords = pair.to.keywords;
  if (fromKeywords === null && toKeywords === null) return null;
  // 줄은 뒤 회차의 키워드로. 뒤 회차를 못 쟀으면 앞 회차의 키워드로
  const rows: KeywordRow[] =
    toKeywords === null
      ? (fromKeywords ?? []).map((keyword) => ({
          text: keyword.text,
          from: keyword.delivered,
          to: null,
        }))
      : toKeywords.map((keyword) => ({
          text: keyword.text,
          from: fromKeywords?.find((other) => other.text === keyword.text)?.delivered ?? null,
          to: keyword.delivered,
        }));
  return {
    rows,
    fromText: keywordText(fromKeywords),
    toText: keywordText(toKeywords),
    delta:
      fromKeywords === null || toKeywords === null
        ? null
        : deltaChip(deliveredCount(toKeywords) - deliveredCount(fromKeywords), '개', true),
    missed: (toKeywords ?? [])
      .filter((keyword) => !keyword.delivered)
      .map((keyword) => keyword.text),
  };
}

// 빠뜨린 키워드 칩 글자: 하나면 그 키워드, 여러 개면 개수
export function missedKeywordText(missed: string[]): string {
  return missed.length === 1 ? `${missed[0]} 빠짐` : `${missed.length}개 빠짐`;
}

// ───────────── 질의응답 지표 ─────────────

export type QaTileKey = 'FOLLOWUP' | 'UNANSWERED';

interface QaTileRule {
  key: QaTileKey;
  title: string;
  formula: string; // 무엇을 무엇으로 나눈 비율인지
  higherIsBetter: boolean;
  count: (qa: CompareQa) => [number, number]; // [분자, 분모]
  target: (targets: CompareTargets) => number;
}

const QA_TILES: QaTileRule[] = [
  {
    key: 'FOLLOWUP',
    title: '꼬리질문 받아낸 비율',
    formula: '받아낸 꼬리질문 / 받은 꼬리질문',
    higherIsBetter: true,
    count: (qa) => [qa.followupHandled, qa.followupReceived],
    target: (targets) => targets.followupHandledRatio,
  },
  {
    key: 'UNANSWERED',
    title: '답 못한 비율',
    formula: '답 못한 답변 / 전체 답변',
    higherIsBetter: false,
    count: (qa) => [qa.unanswered, qa.questionCount],
    target: (targets) => targets.unansweredRatio,
  },
];

export interface QaBar {
  percent: number | null; // 0~100. 분모가 0이면(받은 꼬리질문 없음) null → 화면은 '–'
  fraction: string; // '3/9'
}

export interface QaTile {
  key: QaTileKey;
  title: string;
  formula: string;
  higherIsBetter: boolean;
  from: QaBar;
  to: QaBar;
  delta: DeltaChip | null; // 예 '+31%p'. 한 회차라도 비율이 없으면 null
  targetPercent: number;
  targetText: string; // '목표 70% 이상'
  goal: GoalChip | null; // 뒤 회차 비율이 없으면 null (목표 미달로 보이지 않게)
}

export interface QaCompare {
  questionText: string; // '질문 수 14 → 18개'
  tiles: QaTile[];
}

function qaBar([count, total]: [number, number]): QaBar {
  return { percent: total === 0 ? null : toPercent(count / total), fraction: `${count}/${total}` };
}

// 질의응답을 비교하려면 질의응답 리포트가 있는 회차가 이만큼 있어야 함
export const QA_COMPARE_MIN_ROUNDS = 2;

// 질의응답 리포트가 있는 회차가 2개 미만이면 질의응답은 비교할 수 없음 → 카드에 안내만 보여 줌
export function canCompareQa(rounds: CompareRound[]): boolean {
  return rounds.filter((round) => round.qa !== null).length >= QA_COMPARE_MIN_ROUNDS;
}

// 질의응답 지표를 비교할 수 없을 때 카드에 보여 줄 안내. 비교할 수 있으면 null (#316 승민 님·은주 님)
// - 질의응답은 리허설 회차마다 마지막 연습 하나로 붙음 → 기준은 "질의응답 횟수"가 아니라 "질의응답을 한 회차 수"
// - 그런 회차가 2개 이상이어도 지금 고른 두 회차 중 하나에 없으면 그 회차를 알려 줌 (예전엔 카드가 말없이 사라짐)
export function qaUnavailableMessage(rounds: CompareRound[], pair: ComparePair): string | null {
  if (!canCompareQa(rounds)) {
    return '질의응답은 회차마다 마지막 연습으로 비교해요. 리허설 두 회차 이상에서 질의응답을 해야 비교할 수 있어요';
  }
  const missing = [pair.from, pair.to]
    .filter((round) => round.qa === null)
    .map((round) => `${round.attemptNo}회차`);
  if (missing.length === 0) return null;
  return `${missing.join('와 ')}는 질의응답을 하지 않았어요. 질의응답을 한 두 회차를 고르면 비교할 수 있어요`;
}

// 두 회차 모두 질의응답 연습이 묶여 있을 때만 (하나라도 없으면 null → 카드를 숨김)
export function qaCompare(pair: ComparePair, targets: CompareTargets): QaCompare | null {
  const fromQa = pair.from.qa;
  const toQa = pair.to.qa;
  if (fromQa === null || toQa === null) return null;
  return {
    questionText: `질문 수 ${fromQa.questionCount} → ${toQa.questionCount}개`,
    tiles: QA_TILES.map((rule) => {
      const from = qaBar(rule.count(fromQa));
      const to = qaBar(rule.count(toQa));
      const targetPercent = toPercent(rule.target(targets));
      return {
        key: rule.key,
        title: rule.title,
        formula: rule.formula,
        higherIsBetter: rule.higherIsBetter,
        from,
        to,
        delta:
          from.percent === null || to.percent === null
            ? null
            : deltaChip(to.percent - from.percent, '%p', rule.higherIsBetter),
        targetPercent,
        targetText: `목표 ${targetPercent}% ${rule.higherIsBetter ? '이상' : '이하'}`,
        goal: to.percent === null ? null : goalChip(to.percent, targetPercent, rule.higherIsBetter),
      };
    }),
  };
}

// ───────────── 요약 (가장 좋아진 항목 · 아직 목표 밖 항목) ─────────────

const SUMMARY_ROWS_SHOWN = 3;

export interface SummaryRow {
  key: string;
  label: string;
  fromText: string;
  toText: string;
  chip: string; // 좋아진 항목은 변화량('−55%'), 목표 밖 항목은 이유('15분 초과')
}

export interface PairSummary {
  improved: SummaryRow[]; // 많이 좋아진 것부터 3개까지
  offTarget: SummaryRow[]; // 발표 지표 중 뒤 회차가 아직 목표 밖인 것 (좋아진 항목에 나온 것은 뺌)
}

interface Candidate extends SummaryRow {
  gain: number; // 좋아진 크기 — 횟수·시간은 줄어든 비율(%), 비율 지표는 %p. 0 이하면 좋아진 게 아님
}

// 발표 지표와 질의응답 지표를 한 줄에 놓고, 좋아진 크기가 큰 것부터 고름
// 횟수(군말)는 "몇 % 줄었나", 비율(시선 · 키워드 · 질의응답)은 "몇 %p 움직였나"로 크기를 잼
// 한 회차라도 못 잰 지표(변화 칩이 null)는 요약에 넣지 않음
export function pairSummary(pair: ComparePair, targets: CompareTargets): PairSummary {
  const candidates: Candidate[] = [];
  const offTarget: SummaryRow[] = [];

  const time = timeCompare(pair, targets.presentationMinutes);
  if (time !== null && time.delta !== null && time.toOver && time.limitMinutes !== null) {
    offTarget.push({
      key: 'TIME',
      label: '발표 시간',
      fromText: time.fromText,
      toText: time.toText,
      chip: `${time.limitMinutes}분 초과`,
    });
  }

  const filler = fillerCompare(pair);
  if (filler !== null && filler.delta !== null && filler.from !== null && filler.to !== null) {
    const row = {
      key: 'FILLER',
      label: '군말',
      fromText: `${filler.from}회`,
      toText: `${filler.to}회`,
    };
    const rate =
      filler.from === 0 ? 0 : Math.round(((filler.to - filler.from) / filler.from) * 100);
    candidates.push({ ...row, chip: `${signed(rate)}%`, gain: -rate });
    if (pair.to.fillerInRange === false) offTarget.push({ ...row, chip: '목표 밖' });
  }

  const gaze = gazeCompare(pair, targets.gazeRatio);
  if (
    gaze !== null &&
    gaze.delta !== null &&
    gaze.goal !== null &&
    gaze.from !== null &&
    gaze.to !== null
  ) {
    const row = {
      key: 'GAZE',
      label: '시선 유지',
      fromText: `${gaze.from}%`,
      toText: `${gaze.to}%`,
    };
    candidates.push({ ...row, chip: gaze.delta.text, gain: gaze.to - gaze.from });
    if (gaze.goal.tone === 'bad') offTarget.push({ ...row, chip: gaze.goal.text });
  }

  const keyword = keywordCompare(pair);
  if (keyword !== null && keyword.delta !== null && keyword.missed.length > 0) {
    offTarget.push({
      key: 'KEYWORD',
      label: '핵심 키워드',
      fromText: keyword.fromText,
      toText: keyword.toText,
      chip: missedKeywordText(keyword.missed),
    });
  }

  for (const tile of qaCompare(pair, targets)?.tiles ?? []) {
    if (tile.from.percent === null || tile.to.percent === null || tile.delta === null) continue;
    const diff = tile.to.percent - tile.from.percent;
    candidates.push({
      key: tile.key,
      label: tile.title,
      fromText: `${tile.from.percent}%`,
      toText: `${tile.to.percent}%`,
      chip: tile.delta.text,
      gain: tile.higherIsBetter ? diff : -diff,
    });
  }

  const improved = candidates
    .filter((candidate) => candidate.gain > 0)
    .sort((a, b) => b.gain - a.gain)
    .slice(0, SUMMARY_ROWS_SHOWN)
    .map(({ key, label, fromText, toText, chip }) => ({ key, label, fromText, toText, chip }));
  const improvedKeys = new Set(improved.map((row) => row.key));

  return { improved, offTarget: offTarget.filter((row) => !improvedKeys.has(row.key)) };
}

// ───────────── 회차가 1개일 때 ─────────────

export interface SingleTile {
  key: string;
  label: string;
  value: string; // 큰 글자
  unit: string | null; // 값 옆 작은 글자 ('/ 100', '회', '%')
  accent: boolean; // 값 글자를 청록으로 (발표 점수)
  warn: string | null; // 목표 밖일 때 빨간 칩 글자
}

// 1회차 결과 칸 — 잰 값만 (측정 못 한 지표는 칸을 빼지 않고 '–'로)
export function singleTiles(round: CompareRound, targets: CompareTargets): SingleTile[] {
  const limit = targets.presentationMinutes;
  const over =
    round.durationSec === null || limit === null ? 0 : Math.max(0, round.durationSec - limit * 60);
  const gaze = round.gazeRatio === null ? null : toPercent(round.gazeRatio);
  const gazeTarget = toPercent(targets.gazeRatio);
  const missed = (round.keywords ?? []).filter((keyword) => !keyword.delivered);

  return [
    {
      key: 'SCORE',
      label: '발표 점수',
      value: round.total100 === null ? '–' : String(round.total100),
      unit: '/ 100',
      accent: true,
      warn: null,
    },
    {
      key: 'TIME',
      label: '발표 시간',
      value: round.durationSec === null ? '–' : formatMinSec(round.durationSec),
      unit: null,
      accent: false,
      warn: over > 0 ? `${limit}분 ${formatMinSec(over)} 초과` : null,
    },
    {
      key: 'FILLER',
      label: '군말',
      value: round.fillerCount === null ? '–' : String(round.fillerCount),
      unit: '회',
      accent: false,
      warn: round.fillerInRange === false ? '목표 밖' : null,
    },
    {
      key: 'GAZE',
      label: '시선 유지',
      value: gaze === null ? '–' : String(gaze),
      unit: '%',
      accent: false,
      warn: gaze !== null && gaze < gazeTarget ? `목표 ${gazeTarget}% 이상` : null,
    },
    {
      key: 'KEYWORD',
      label: '핵심 키워드',
      value: round.keywords === null ? '–' : String(deliveredCount(round.keywords)),
      unit: round.keywords === null ? null : `/ ${round.keywords.length}`,
      accent: false,
      warn: missed.length > 0 ? missedKeywordText(missed.map((keyword) => keyword.text)) : null,
    },
  ];
}

// ── 발표 시간 막대: 점 위 글자 자리 ──

const LABEL_FLIP_AT = 85; // 점이 막대 오른쪽 끝에 가까우면 글자를 점 왼쪽으로 붙임 (칸 밖으로 나가지 않게)

const LABEL_CLOSE_GAP = 16; // 두 점이 막대의 이 비율(%)보다 가까우면 글자를 양옆으로 나눔
const LABEL_EDGE = 15; // 막대 왼쪽 끝에서 이 비율(%) 안이면 글자를 점 왼쪽으로 못 붙임 (칸 밖으로 나감)

// 점 위 글자 자리: 더 왼쪽 점은 가운데, 더 오른쪽 점은 점에서 시작 (피그마와 같음)
// 두 점이 가까우면(예: 6:44와 6:47) 가운데 글자와 오른쪽 글자가 겹쳐서 → 왼쪽 점 글자는 점 왼쪽으로, 오른쪽 점 글자는 점 오른쪽으로 (12/3)
// 멀어도 왼쪽 점이 막대 왼쪽 끝에 가까우면 가운데 글자가 칸 밖으로 나가서 → 점에서 시작
// 다른 회차를 못 쟀으면(other가 null) 점이 하나뿐 → 가운데, 막대 양끝에서는 칸 안쪽으로
export function labelSide(at: number, other: number | null): 'center' | 'start' | 'end' {
  if (other === null) return at < LABEL_EDGE ? 'start' : at > LABEL_FLIP_AT ? 'end' : 'center';
  const isLeft = at < other || (at === other && at <= 50);
  if (Math.abs(at - other) < LABEL_CLOSE_GAP) {
    if (isLeft) return at >= LABEL_EDGE ? 'end' : 'start';
    return at > LABEL_FLIP_AT ? 'end' : 'start';
  }
  if (isLeft) return at < LABEL_EDGE ? 'start' : 'center';
  return at > LABEL_FLIP_AT ? 'end' : 'start';
}

// 두 점이 가까우면 앞 회차 글자를 한 줄 위로 올림 (막대 너비와 상관없이 안 겹치게)
// 양옆으로 나눠도 글자가 점 쪽으로 조금씩 들어와서, 거의 같은 자리(예: 44.8 · 45.2)면 겹침
// 막대 양끝(예: 90·93, 5·8)에서는 양옆으로도 못 나눔 (#320 승민 님: 둘 다 제한 시간을 넘긴 회차를 비교하면 오른쪽 끝에서 실제로 나옴)
export function labelsOverlap(fromAt: number, toAt: number): boolean {
  return Math.abs(fromAt - toAt) < LABEL_CLOSE_GAP;
}
