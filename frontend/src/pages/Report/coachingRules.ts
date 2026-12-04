// pages/Report/coachingRules.ts — 리포트 첫 화면 코칭 카드(최대 3장)와 접힌 상세의 규칙 (W-F2, 작업 명세 F3·C5·C9)
// 첫 화면: 고칠 장면 카드 최대 세 장 — 모양은 리포트의 '문제 구간'·근거 카드와 같게 (12/3 인서 님 피드백)
//   제목 'N장 · 무엇'(장 번호는 장별 시간에서 찾음) · 엔진이 본 것(회색) · 메시지 글(따옴표) · → 다음 연습 · ▶ 장면 보기
//   메시지 ID(M1)·엔진 용어(측정/관찰)는 화면에 쓰지 않음
//   ① 사전 코칭에서 고른 목표와 연결된 엔진 장면 → 장면 카드가 없으면 같은 메시지의 선택 결과가 한 자리
//      (장면 없이 목표대로 한(OBSERVED) 선택 결과는 ② 뒤로)
//   ② 그 밖의 엔진 장면 (엔진이 준 순서)
//   ③ 장면·목표가 하나도 없으면(옛 리포트 포함) 기존 요약 규칙(overallRules.deliveryVerdict)을 세 장 안에서
//   근거가 없으면 0장 → 화면은 빈 상태
// 메시지가 같으면 한 장만, 메시지 없는 장면은 구간이 같을 때 한 장만
// 단서 세 숫자(cuesExpected·cuesMeasurable·cuesObserved)와 판정 가능 비율은 화면에 쓰지 않음 (F7)
import type { ReportMessageCheck } from '@/types/api';
import { deliveryVerdict, type VerdictTone } from './overallRules';
import type {
  CoachingOutcome,
  EmphasisRow,
  Observation,
  Plan,
  ReportScenes,
  ReportWithScenes,
  SceneCard,
} from './sceneTypes';

export const MAX_COACHING_CARDS = 3;

export interface CoachingCard {
  key: string;
  title: string; // 'N장 · 무엇' (장을 모르면 무엇만)
  label: string; // 무엇만 (예 '작아진 목소리') — 메시지가 없는 줄의 굵은 글
  category: string; // 칸 맨 위 분류 (예 '핵심 문장', '발표 톤', '군말')
  icon: CoachingIcon; // 분류 아이콘
  headline: string; // 굵은 행동 제목 (예 '결론에 힘 싣기') — 장면 종류별 규칙 문구, LLM 안 씀
  description: string; // 회색 한 문장 — 어떻게 할지 (엔진 다음 행동 문장 또는 요약 규칙의 고칠 것)
  planNote: string | null; // 고른 목표와 이번 결과 (예 '고른 목표 · 이번엔 0.2초'). 안 골랐으면 null
  slideNo: number | null; // 그 시각에 발표하던 장. 모르면 null
  source: 'plan' | 'scene' | 'summary'; // 고른 목표의 결과 / 엔진 장면 / 기존 요약 규칙
  messageId: string | null; // 있으면 '이 문장 다시 말하기'를 열 수 있음
  messageText: string | null;
  t0: number | null; // 없는 시각은 만들지 않음
  t1: number | null;
  what: string; // 무엇
  next: string | null; // 다음 행동
  tag: string | null; // 요약 규칙 카드의 칩 (예 '말'). 장면 카드는 null
  tone: VerdictTone | null; // 요약 규칙 카드의 색
  evidenceLevel: '측정' | '관찰' | null;
  confidenceBadge: string | null;
  confidence: string | null; // 사용자에게 보일 확실도 (엔진 '상' → '확실도 높음', '중' → '확실도 보통')
  plan: Plan | null; // 고른 목표. 안 골랐으면 null
  observation: Observation | null; // 그 목표의 관측. 안 골랐으면 null
}

export interface CoachingFirstScreen {
  headline: string | null; // 요약 규칙으로 채웠을 때만 그 한 줄
  cards: CoachingCard[];
  holds: string[]; // 측정 보류 이유 (찍기 점검·시선 못 잼 등)
}

// 예전 백엔드는 scenes를 안 줌(undefined) — null과 같이 '없음'
function scenesOf(report: ReportWithScenes): ReportScenes | null {
  return report.scenes ?? null;
}

// 메시지 판정(evidence.messages)에서 그 메시지 — 글·말한 시각을 찾을 때
function messageCheckOf(report: ReportWithScenes, messageId: string): ReportMessageCheck | null {
  const messages = report.evidence.messages;
  if (messages === null) return null;
  return (
    [...messages.delivered, ...messages.missed].find((message) => message.id === messageId) ?? null
  );
}

function messageTextOf(
  report: ReportWithScenes,
  messageId: string,
  emphasis: EmphasisRow | undefined,
): string | null {
  return emphasis?.messageText ?? messageCheckOf(report, messageId)?.text ?? null;
}

// 서버가 null을 보낼 수 있는 칸을 읽을 때 쓰는 모양 (타입에는 null이 없는 칸)
type Nullable<T> = { [K in keyof T]: T[K] | null };

interface PlanResult {
  messageId: string;
  plan: Plan;
  observation: Observation | null;
  t0: number | null;
  t1: number | null;
  emphasis: EmphasisRow | undefined;
}

// 고른 목표의 결과를 메시지마다 하나 — 시각이 있는 emphasis 행을 먼저, 없으면 coachingOutcomes
// 순서: 시각 순, 시각이 없으면 뒤로 (같으면 메시지 번호 순)
function planResults(scenes: ReportScenes): PlanResult[] {
  const byMessage = new Map<string, PlanResult>();
  for (const row of scenes.emphasis) {
    if (row.messageId === null || row.selectedPlan === null || byMessage.has(row.messageId))
      continue;
    byMessage.set(row.messageId, {
      messageId: row.messageId,
      plan: row.selectedPlan,
      observation: row.planObservation,
      t0: row.t0,
      t1: row.t1,
      emphasis: row,
    });
  }
  // 타입은 messageId·selectedPlan이 늘 있다고 하지만, 서버(ReportScenesReader)는 엔진이 그 칸을 빼먹은 행도 null로 그대로 보냄
  // → 그런 행은 건너뜀 (아래 정렬이 messageId 글자를 비교해서, null이 하나라도 있으면 화면이 멈춤) (#343 리뷰)
  for (const outcome of scenes.coachingOutcomes as Array<Nullable<CoachingOutcome>>) {
    if (outcome.messageId === null || outcome.selectedPlan === null) continue;
    if (byMessage.has(outcome.messageId)) continue;
    byMessage.set(outcome.messageId, {
      messageId: outcome.messageId,
      plan: outcome.selectedPlan,
      observation: outcome.planObservation,
      t0: outcome.t0,
      t1: outcome.t1,
      emphasis: undefined,
    });
  }
  return [...byMessage.values()].sort((a, b) => {
    if (a.t0 !== null && b.t0 !== null) return a.t0 - b.t0;
    if (a.t0 !== null) return -1;
    if (b.t0 !== null) return 1;
    return a.messageId.localeCompare(b.messageId, undefined, { numeric: true });
  });
}

// 그 메시지에 사전 코칭에서 고른 목표 — 위와 같은 순서(emphasis 먼저, 없으면 coachingOutcomes). 없으면 null
export function selectedPlanOf(report: ReportWithScenes, messageId: string): Plan | null {
  const scenes = scenesOf(report);
  if (scenes === null) return null;
  return planResults(scenes).find((result) => result.messageId === messageId)?.plan ?? null;
}

// 엔진 장면 카드 종류(scene_cards[].id = 엔진 analysis/scenes.py의 kind) → 제목의 '무엇'
const SCENE_TITLE: Record<string, string> = {
  filler_before_message: '핵심 문장 앞 군말',
  quiet_message: '작아진 목소리',
  hedged_number: '숫자에 추정 표현',
  promise: '확신 표현에서 고개 숙임',
  reading: '슬라이드 읽기',
  deictic_no_point: '화면을 가리키지 않음',
  MID_PAUSE: '문장 중간 멈춤',
  FILLER: '군말',
};

// 요약 규칙 줄(overallRules VerdictLine.key) → 제목의 '무엇'
const SUMMARY_TITLE: Record<string, string> = {
  time: '제한 시간 초과',
  hedge: "'~것 같습니다' 말투",
  FAST_SPEECH: '말 빠르기',
  SLOW_SPEECH: '늘어지는 말',
  FILLER: '군말',
  MID_PAUSE: '문장 중간 멈춤',
  LONG_SILENCE: '긴 침묵',
  QUIET_VOICE: '작아진 목소리',
  TRAILING_DROP: '흐려진 말끝',
  GAZE_AWAY: '청중 보기',
  SLIDE_STARE: '슬라이드만 보기',
  FACE_TOUCH: '얼굴 만지기',
  BODY_SWAY: '몸 흔들림',
};

export type CoachingIcon = 'mic' | 'bars' | 'pause' | 'clock' | 'eye' | 'hand';

interface Look {
  category: string;
  icon: CoachingIcon;
  headline: string; // 굵은 행동 제목 — 짧게, 무엇을 할지
}

// 엔진 장면 종류(scene_cards[].id) → 분류·아이콘·행동 제목 (12/3 인서 님 참고 화면: 분류 · 짧은 행동 제목 · 한 문장)
// 엔진이 잰 것만 말함 — '안 들렸다'·'의심한다' 같은 해석은 쓰지 않음 (#327 승민 님, F7)
const SCENE_LOOK: Record<string, Look> = {
  filler_before_message: { category: '핵심 문장', icon: 'mic', headline: '핵심 문장은 “음” 없이' },
  hedged_number: { category: '핵심 문장', icon: 'mic', headline: '숫자는 단정해서 말하기' },
  quiet_message: { category: '발표 톤', icon: 'bars', headline: '결론에 힘 싣기' },
  promise: { category: '시선', icon: 'eye', headline: '약속할 땐 고개 들기' },
  reading: { category: '시선', icon: 'eye', headline: '슬라이드 말고 청중 보기' },
  deictic_no_point: { category: '손짓', icon: 'hand', headline: '말한 곳을 손으로 짚기' },
  MID_PAUSE: { category: '멈춤', icon: 'pause', headline: '문장 끝에서 끊기' },
  FILLER: { category: '군말', icon: 'pause', headline: '‘음, 어’ 대신 잠깐 쉬기' },
};

// 몸·시선 근거 장면 — E13 확인 전이라 앞세우지 않음 (F11, #327 승민 님 5) → 같은 묶음 안에서 뒤로
const BODY_SCENES = new Set(['promise', 'reading', 'deictic_no_point']);

// 고른 행동 종류 → 장면 없이 목표 결과만 있는 칸의 행동 제목
const PLAN_HEADLINE: Record<Plan['kind'], string> = {
  PAUSE: '고른 쉼 지키기',
  VOLUME: '고른 크기로 말하기',
  PITCH: '높낮이 살리기',
  SLOWER: '고른 속도로 천천히',
  GESTURE: '고른 손짓 더하기',
};

// 요약 규칙 줄(overallRules VerdictLine.key) → 분류·아이콘·행동 제목
const SUMMARY_LOOK: Record<string, Look> = {
  time: { category: '시간', icon: 'clock', headline: '제한 시간 안에 끝내기' },
  hedge: { category: '말투', icon: 'mic', headline: '‘~입니다’로 끊기' },
  FAST_SPEECH: { category: '말 빠르기', icon: 'bars', headline: '숫자 앞에서 속도 늦추기' },
  SLOW_SPEECH: { category: '말 빠르기', icon: 'bars', headline: '문장 짧게 끊기' },
  FILLER: { category: '군말', icon: 'pause', headline: '‘음, 어’ 대신 잠깐 쉬기' },
  MID_PAUSE: { category: '멈춤', icon: 'pause', headline: '문장 끝에서 끊기' },
  LONG_SILENCE: { category: '멈춤', icon: 'pause', headline: '장마다 첫 문장 외우기' },
  QUIET_VOICE: { category: '발표 톤', icon: 'bars', headline: '끝까지 같은 크기로' },
  TRAILING_DROP: { category: '발표 톤', icon: 'bars', headline: '말끝까지 또렷하게' },
  GAZE_AWAY: { category: '시선', icon: 'eye', headline: '청중 보고 말하기' },
  SLIDE_STARE: { category: '시선', icon: 'eye', headline: '슬라이드 말고 청중 보기' },
  FACE_TOUCH: { category: '자세', icon: 'hand', headline: '손은 허리 높이에' },
  BODY_SWAY: { category: '자세', icon: 'hand', headline: '발 고정하기' },
};

function valueOf(observation: Observation): string {
  const value = formatValue(observation.value, observation.unit);
  return value === null ? '' : ` ${value}`;
}

// 고른 목표와 이번 결과 — 이번 회차만 말함 (지난 회차를 보지 않으니 '이번에도'라고 하지 않음, #327 승민 님 2)
function planNoteOf(observation: Observation | null): string | null {
  if (observation === null) return null;
  if (observation.status === 'OBSERVED')
    return `고른 목표 · 이번엔 지켰어요${valueOf(observation)}`;
  if (observation.status === 'NOT_OBSERVED')
    return `고른 목표 · 이번엔 안 됐어요${valueOf(observation)}`;
  return `고른 목표 · 확인 못 함 (${observation.reason ?? '근거 부족'})`;
}

const CONFIDENCE_TEXT: Record<string, string> = { 상: '확실도 높음', 중: '확실도 보통' };

export function confidenceText(badge: string | null): string | null {
  if (badge === null || badge.trim() === '') return null;
  return CONFIDENCE_TEXT[badge] ?? `확실도 ${badge}`;
}

// 그 시각에 발표하던 장 (장별 시간 · 말 빠르기 막대와 같은 자료). 모르면 null
export function slideAt(report: ReportWithScenes, sec: number | null): number | null {
  if (sec === null) return null;
  const span = report.slideTimeline?.slides.find(
    (slide) =>
      slide.startSec !== null &&
      slide.endSec !== null &&
      slide.startSec <= sec &&
      sec < slide.endSec,
  );
  return span?.page ?? null;
}

// 엔진 id는 종류 이름이라 같은 종류가 여러 장일 수 있음 → 종류+시각으로 한 장을 가림
function sceneKey(card: SceneCard): string {
  return `${card.id}-${card.t0}`;
}

// 장면 없이 선택 결과만 있는 카드의 제목 — 결과를 바로 알 수 있게
const PLAN_TITLE: Record<Observation['status'], string> = {
  OBSERVED: '고른 목표대로 했어요',
  NOT_OBSERVED: '고른 목표가 안 보였어요',
  UNAVAILABLE: '고른 목표 판단 보류',
};

// 모르는 종류는 메시지가 있으면 '핵심 문장', 없으면 받은 이름으로
function lookOf(look: Look | undefined, hasMessage: boolean, fallback = '전달'): Look {
  if (look !== undefined) return look;
  return hasMessage
    ? { category: '핵심 문장', icon: 'mic', headline: '이 문장 다시 다듬기' }
    : { category: fallback, icon: 'bars', headline: fallback };
}

function titleWith(slide: number | null, what: string): string {
  return slide === null ? what : `${slide}장 · ${what}`;
}

function sceneCard(
  card: SceneCard,
  report: ReportWithScenes,
  plan: PlanResult | null,
): CoachingCard {
  return {
    // 엔진 id는 종류 이름이라 같은 종류가 두 장일 수 있음 → 시각을 붙여 겹치지 않게
    key: `scene-${sceneKey(card)}`,
    title: titleWith(slideAt(report, card.t0), SCENE_TITLE[card.id] ?? '전달'),
    label: SCENE_TITLE[card.id] ?? '전달',
    ...lookOf(SCENE_LOOK[card.id], card.messageId !== null),
    description: card.nextAction,
    planNote: planNoteOf(plan?.observation ?? null),
    slideNo: slideAt(report, card.t0),
    source: 'scene',
    messageId: card.messageId,
    messageText:
      card.messageId === null ? null : messageTextOf(report, card.messageId, plan?.emphasis),
    t0: card.t0,
    t1: card.t1,
    what: card.observation,
    next: card.nextAction,
    tag: null,
    tone: null,
    evidenceLevel: card.evidenceLevel,
    confidenceBadge: card.confidenceBadge,
    confidence: confidenceText(card.confidenceBadge),
    plan: plan?.plan ?? null,
    observation: plan?.observation ?? null,
  };
}

function planCard(result: PlanResult, report: ReportWithScenes): CoachingCard {
  const messageText = messageTextOf(report, result.messageId, result.emphasis);
  return {
    key: `plan-${result.messageId}`,
    title: titleWith(
      slideAt(report, result.t0),
      result.observation === null ? '고른 목표' : PLAN_TITLE[result.observation.status],
    ),
    label: result.observation === null ? '고른 목표' : PLAN_TITLE[result.observation.status],
    // 목표만 있는 카드는 결과가 곧 할 말 — 직설 한 줄에 결과를 담고 결과 줄은 따로 두지 않음
    category: '핵심 문장',
    icon: 'mic',
    headline: PLAN_HEADLINE[result.plan.kind] ?? '고른 목표 지키기',
    description: result.plan.instruction,
    planNote: planNoteOf(result.observation),
    slideNo: slideAt(report, result.t0),
    source: 'plan',
    messageId: result.messageId,
    messageText,
    t0: result.t0,
    t1: result.t1,
    // 장면 카드가 없으니 '엔진이 본 것'은 그 문장의 관측만. 없으면 비움 (목표의 결과는 결과 칩이 보여 줌)
    what: result.emphasis?.observed ?? '',
    next: null, // 고른 행동은 '내가 고른 목표' 상자에 이미 있음 — 같은 글을 두 번 쓰지 않음
    tag: null,
    tone: null,
    evidenceLevel: null,
    confidenceBadge: null,
    confidence: null,
    plan: result.plan,
    observation: result.observation,
  };
}

// 요약 규칙 — 고칠 점(bad·warn)만 카드로, 회색(못 잰 것)은 측정 보류 이유로
function summaryScreen(report: ReportWithScenes, holds: string[]): CoachingFirstScreen {
  const verdict = deliveryVerdict(report);
  const cards: CoachingCard[] = verdict.lines
    .filter((line) => line.tone === 'bad' || line.tone === 'warn')
    .slice(0, MAX_COACHING_CARDS)
    .map((line) => ({
      key: `summary-${line.key}`,
      title: SUMMARY_TITLE[line.key] ?? line.tag,
      label: SUMMARY_TITLE[line.key] ?? line.tag,
      ...lookOf(SUMMARY_LOOK[line.key], false, line.tag),
      description: line.fix ?? line.text,
      planNote: null,
      slideNo: null,
      source: 'summary',
      messageId: null,
      messageText: null,
      t0: null,
      t1: null,
      what: line.text,
      next: line.fix,
      tag: line.tag,
      tone: line.tone,
      evidenceLevel: null,
      confidenceBadge: null,
      confidence: null,
      plan: null,
      observation: null,
    }));
  const neutral = verdict.lines.filter((line) => line.tone === 'neutral').map((line) => line.text);
  return {
    headline: cards.length === 0 ? null : verdict.headline,
    cards,
    holds: [...holds, ...neutral.filter((text) => !holds.includes(text))],
  };
}

// 찍기 점검에서 확인되지 않은 것 (참고용은 뺌)
function captureHolds(scenes: ReportScenes | null): string[] {
  if (scenes === null || scenes.captureCheck === null) return [];
  return scenes.captureCheck.items
    .filter((item) => !item.informational && item.ok !== true)
    .map((item) => item.message);
}

function matchesGoal(scene: SceneCard, result: PlanResult) {
  if (scene.messageId !== result.messageId) return false;
  if (result.plan.kind !== 'VOLUME') return true;
  return result.t0 !== null && result.t1 !== null && scene.t0 < result.t1 && result.t0 < scene.t1;
}

export function coachingCards(report: ReportWithScenes): CoachingFirstScreen {
  const scenes = scenesOf(report);
  const holds = captureHolds(scenes);
  if (scenes === null) return summaryScreen(report, holds);

  const results = planResults(scenes);
  const planByMessage = new Map(results.map((result) => [result.messageId, result]));
  const cards: CoachingCard[] = [];
  const usedMessages = new Set<string>();
  const usedSpans = new Set<string>();
  const usedScenes = new Set<string>();

  function push(card: CoachingCard, sceneId: string | null) {
    if (card.messageId !== null) {
      if (card.source !== 'plan' || card.plan?.kind !== 'VOLUME') usedMessages.add(card.messageId);
    } else usedSpans.add(`${card.t0}-${card.t1}`);
    if (sceneId !== null) usedScenes.add(sceneId);
    cards.push(card);
  }

  // ① 고른 목표 — 같은 메시지의 엔진 장면이 있으면 그 장면, 없으면 선택 결과
  //   단 장면 없이 '목표대로 했어요'(OBSERVED)·'확인 못 함'(UNAVAILABLE)인 선택 결과는 ② 뒤로
  //   — 잘한 칸·잴 수 없었던 칸이 고칠 장면을 밀어내지 않게 (#327 은주 님, 승민 님 4)
  const observedOnly: PlanResult[] = [];
  for (const result of results) {
    const scene = scenes.cards.find((card) => matchesGoal(card, result));
    const status = result.observation?.status;
    // 몸·시선 근거 장면은 목표에 붙어 있어도 여기서 넣지 않고 ②의 뒤쪽 차례로 — 거기서 목표를 붙임 (F11, #327 지원 님)
    if (scene !== undefined && BODY_SCENES.has(scene.id)) continue;
    if (scene !== undefined) push(sceneCard(scene, report, result), sceneKey(scene));
    else if (status === 'OBSERVED' || status === 'UNAVAILABLE') observedOnly.push(result);
    else push(planCard(result, report), null);
  }
  // ② 그 밖의 엔진 장면 — 몸·시선 근거 장면은 뒤로 (F11, #327 승민 님 5)
  const ordered = [
    ...scenes.cards.filter((scene) => !BODY_SCENES.has(scene.id)),
    ...scenes.cards.filter((scene) => BODY_SCENES.has(scene.id)),
  ];
  for (const scene of ordered) {
    if (usedScenes.has(sceneKey(scene))) continue;
    const candidate = scene.messageId === null ? undefined : planByMessage.get(scene.messageId);
    const plan = candidate && matchesGoal(scene, candidate) ? candidate : null;
    if (scene.messageId !== null && usedMessages.has(scene.messageId)) {
      if (
        plan?.plan.kind !== 'VOLUME' ||
        cards.some((c) => c.messageId === scene.messageId && c.plan)
      )
        continue;
    }
    if (scene.messageId === null && usedSpans.has(`${scene.t0}-${scene.t1}`)) continue;
    push(sceneCard(scene, report, plan), sceneKey(scene));
  }
  for (const result of observedOnly) push(planCard(result, report), null);

  // ③ 카드가 하나도 없으면 요약 규칙
  if (cards.length === 0) return summaryScreen(report, holds);
  return { headline: null, cards: cards.slice(0, MAX_COACHING_CARDS), holds };
}

// ── 고른 목표의 관측 문장 ──

const relativeDb = new Intl.NumberFormat('ko-KR', {
  maximumFractionDigits: 2,
  roundingMode: 'trunc',
  signDisplay: 'exceptZero',
});

function formatValue(value: number | boolean | null, unit: string | null): string | null {
  if (typeof value !== 'number') return null;
  const rounded = Math.round(value * 10) / 10;
  if (unit === 'dB') return `주변 대비 ${relativeDb.format(value)} dB`;
  return `${rounded}${unit ?? ''}`;
}

export function observationText(observation: Observation): string {
  if (observation.status === 'UNAVAILABLE') {
    return `판단 보류 · ${observation.reason ?? '확인할 근거가 부족해요'}`;
  }
  const head = observation.status === 'OBSERVED' ? '목표대로 했어요' : '이번에는 보이지 않았어요';
  const value = formatValue(observation.value, observation.unit);
  return value === null ? head : `${head} · ${value}`;
}

// ── 상세: 그 회차에 쓴 기준 (리포트에 남은 context — 지금 제안의 유형이 아니라 분석 당시 값) ──

export function contextLabel(context: string[] | undefined): string {
  if (context?.includes('request')) return '설득형 기준';
  if (context?.includes('engagement')) return '청중 참여형 기준';
  return '공통 기준';
}

// ── 상세: 유형별 확인 항목 (structure 항목의 checks) ──

export type CheckStatus = '충족' | '미충족' | '판단 보류';

export interface CheckRow {
  id: string;
  label: string;
  status: CheckStatus;
  tone: 'good' | 'bad' | 'neutral';
  quote: string | null; // 근거로 잡은 말. 없으면 null
  reason: string | null; // 충족으로 보지 않은 이유 (엔진 rejected). 없으면 null
  wait: string | null; // P1: 질문 뒤 쉼. 그 칸이 없는 항목은 null
  note: string | null; // P2 보류 등 덧붙일 설명
}

const CHECK_TONE: Record<CheckStatus, CheckRow['tone']> = {
  충족: 'good',
  미충족: 'bad',
  '판단 보류': 'neutral',
};

function checkStatus(pass: boolean | null): CheckStatus {
  return pass === true ? '충족' : pass === false ? '미충족' : '판단 보류';
}

function waitText(sec: number | null): string {
  if (sec === null) return '질문 뒤 쉼은 재지 못했어요';
  if (sec === 0) return '질문 뒤 바로 이어 말했어요 (0초)';
  return `질문 뒤 ${Math.round(sec * 10) / 10}초 기다렸어요`;
}

export function checkRows(report: ReportWithScenes): CheckRow[] {
  const checks = report.items.find((item) => item.key === 'structure')?.checks ?? [];
  return checks.map((check) => ({
    id: check.id,
    label: check.label,
    status: checkStatus(check.pass),
    tone: CHECK_TONE[checkStatus(check.pass)],
    // 근거로 잡은 말은 충족일 때만 (#409 — 미충족·보류의 인용은 판정 근거가 아님)
    quote: check.pass === true && check.quote.trim() !== '' ? check.quote : null,
    reason: check.pass === true || check.rejected.trim() === '' ? null : check.rejected,
    // 칸이 아예 없으면(undefined) 그 항목은 쉼을 재는 항목이 아님
    wait:
      check.pass === true && check.waitAfterSec !== undefined ? waitText(check.waitAfterSec) : null,
    note:
      check.id === 'P2' && check.pass === null
        ? '혼자 찍은 연습이라 청중 반응은 확인할 수 없어요. 점수에서 빼요.'
        : check.id === 'R2' && check.pass === null
          ? '요청 발언을 확인하지 못해 요청의 구체성은 판단을 보류했어요.'
          : null,
  }));
}

// 확인 항목 머리 오른쪽의 개수 (0개인 상태는 뺌) 예) 충족 1 · 미충족 1
export function checkSummary(
  rows: CheckRow[],
): { status: CheckStatus; tone: CheckRow['tone']; count: number }[] {
  return (Object.keys(CHECK_TONE) as CheckStatus[])
    .map((status) => ({
      status,
      tone: CHECK_TONE[status],
      count: rows.filter((row) => row.status === status).length,
    }))
    .filter((part) => part.count > 0);
}

export function strategyRows(report: ReportWithScenes) {
  const ids = new Set<string>();
  if (report.context?.includes('request')) for (const id of ['R1', 'R2']) ids.add(id);
  if (report.context?.includes('engagement')) for (const id of ['P1', 'P2']) ids.add(id);
  return checkRows(report).filter((row) => ids.has(row.id));
}

export function strategyScene(report: ReportWithScenes, row: CheckRow) {
  // 이 API에는 구성 체크 시각이 없다. 같은 실제 발언이 한 번만 확인된 경우에만 연결한다.
  if (row.status !== '충족' || !row.quote) return null;
  const matches =
    report.evidence.messages?.delivered.filter(
      (message) => message.quote?.trim() === row.quote?.trim(),
    ) ?? [];
  if (matches.length !== 1 || matches[0].startSec === null) return null;
  const { id, startSec } = matches[0];
  const spans =
    report.scenes?.emphasis.filter(
      (span) => id !== null && span.messageId === id && span.t0 <= startSec && startSec < span.t1,
    ) ?? [];
  const gesture = spans.length === 1 && spans[0].cues.gesture === true;
  return { startSec, gesture };
}

// ── 상세: 메시지별 결과 (메시지마다 시각 또는 보류 사유, 고른 목표, '이 문장 다시 말하기') ──

export interface MessageRow {
  messageId: string;
  text: string | null;
  t0: number | null;
  hold: string | null; // 시각이 없을 때 그 이유
  observed: string | null; // 엔진이 본 그 문장의 전달 (단서 숫자 없이)
  plan: Plan | null;
  observation: Observation | null;
}

export function messageRows(report: ReportWithScenes): MessageRow[] {
  const scenes = scenesOf(report);
  const results = scenes === null ? [] : planResults(scenes);
  const ids = new Set<string>();
  const messages = report.evidence.messages;
  if (messages !== null) {
    for (const message of [...messages.delivered, ...messages.missed]) {
      if (message.id !== null) ids.add(message.id);
    }
  }
  for (const row of scenes?.emphasis ?? []) if (row.messageId !== null) ids.add(row.messageId);
  for (const result of results) ids.add(result.messageId);

  return [...ids]
    .sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))
    .map((messageId) => {
      const result = results.find((item) => item.messageId === messageId) ?? null;
      const volume = result?.plan.kind === 'VOLUME';
      const emphasis = volume
        ? result.emphasis
        : scenes?.emphasis.find((row) => row.messageId === messageId);
      const check = messageCheckOf(report, messageId);
      const t0 = volume ? result.t0 : (emphasis?.t0 ?? result?.t0 ?? check?.startSec ?? null);
      const missed = messages?.missed.some((message) => message.id === messageId) ?? false;
      let hold: string | null = null;
      if (t0 === null) {
        if (result?.observation?.status === 'UNAVAILABLE' && result.observation.reason !== null) {
          hold = result.observation.reason;
        } else if (missed) {
          hold = '말하지 않은 메시지예요';
        } else {
          hold = '발표에서 이 메시지의 위치를 찾지 못했어요';
        }
      }
      return {
        messageId,
        text: messageTextOf(report, messageId, emphasis),
        t0,
        hold,
        observed: emphasis?.observed ?? null,
        plan: result?.plan ?? null,
        observation: result?.observation ?? null,
      };
    });
}
