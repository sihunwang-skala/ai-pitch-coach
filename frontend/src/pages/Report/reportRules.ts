// pages/Report/reportRules.ts — 발표 리포트에서 "무엇을 보여 줄지" 고르는 규칙
// 화면 모양(컴포넌트)과 나눠 둠: 규칙만 바꿔도 화면은 그대로, 나중에 테스트하기도 쉬움
import type {
  AttemptSummary,
  ReportAlert,
  ReportHabits,
  ReportHeader,
  ReportItem,
  ReportScore,
  ReportScorePoint,
  ReportSlideSpan,
  ReportView,
} from '@/types/api';
import { formatMonthDay } from '@/utils/date';
import { formatClock, formatDuration } from '@/utils/duration';

// 영상 옆 "문제 구간" 목록에 넣을 구간 (누르면 그 시각부터 재생)
// 고칠 점만 (제목이 "문제 구간"이라 잘한 점·판단 보류는 뺌), 눌러서 갈 시각이 있는 것만. 순서는 서버가 준 시작 시각 순
export function pickProblems(alerts: ReportAlert[]): ReportAlert[] {
  return alerts
    .filter((alert) => alert.type === 'improve')
    .filter((alert) => alert.startSec !== null);
}

// 장 막대에서 고른 장 안의 문제 구간 (12/4 인서 님 — 전체 대신 그 장 것만)
// 그 장의 시작~끝 안에서 시작한 구간만. 같은 장으로 돌아가면 칸이 따로라 시각으로 나눔. 말하지 않고 넘긴 장(시각 없음)은 없음
// 구간에 장 번호가 붙어 있으면 그 번호도 맞아야 함 — 목록 제목('7장 · …')과 고른 장이 어긋나지 않게
export function problemsInSlide(problems: ReportAlert[], slide: ReportSlideSpan): ReportAlert[] {
  const { startSec, endSec, page } = slide;
  if (startSec === null || endSec === null) return [];
  return problems.filter(
    (problem) =>
      problem.startSec !== null &&
      problem.startSec >= startSec &&
      problem.startSec < endSec &&
      (problem.slide === null || page === null || problem.slide === page),
  );
}

// 점수 영역에 보여 줄 "얼마나 늘었나"
export interface ScoreTrend {
  // 꺾은선에 찍힌 회차 수 → "3개 회차 비교". 실제 연습 횟수와 다를 수 있어서(기준표가 바뀌었거나 영상만 올린 회차는 빠짐)
  // "n회 연습"이 아니라 "n개 회차 비교"로 보여 줌 (인서 님 #102 리뷰 2번)
  pointCount: number;
  previous: { attemptNo: number; diff: number } | null; // 바로 앞 점과의 차이 → "▲ 4점 2회차보다". 없으면 칩 안 보임
  fromFirst: number | null; // 첫 점과의 차이 → "처음보다 +9점". 없으면 그 글은 안 보임
}

type ScoredPoint = ReportScorePoint & { total100: number };

// 점수 영역의 "▲ 4점 2회차보다" · "3개 회차 비교 · 처음보다 +9점"
// history는 서버가 이미 "나란히 둘 수 있는 회차"만 골라서 회차 순으로 줌 → 여기서는 차이만 계산
export function pickScoreTrend(score: ReportScore): ScoreTrend {
  const pointCount = score.history.length;
  const total = score.total100;
  if (total === null) return { pointCount, previous: null, fromFirst: null }; // 이번 점수가 없으면 비교할 게 없음

  // 점수가 있는 점만 (총점이 없는 회차는 비교 대상이 아님). 마지막 점 = 이번 회차
  // `point is ScoredPoint`: "걸러 낸 뒤엔 total100이 number"라고 TS에 알려 줌 → 아래에서 null 검사를 또 안 해도 됨
  const scored = score.history.filter((point): point is ScoredPoint => point.total100 !== null);
  const before = scored.at(-2); // 이번 회차 바로 앞 점. 이번 회차뿐이면 undefined
  const first = scored[0]; // 점이 하나뿐이면 이번 회차 자신

  return {
    pointCount,
    previous:
      before === undefined ? null : { attemptNo: before.attemptNo, diff: total - before.total100 },
    fromFirst: first === undefined || first === scored.at(-1) ? null : total - first.total100,
  };
}

// 항목 카드의 상태 — 카드 색과 칩 글자
// warn: 기준 밖 지표가 있음(노랑) · good: 다 재서 모두 기준 안(초록) · partial: 잰 지표는 기준 안인데 못 잰 지표가 있음
// reference: 총점에 안 넣는 참고용 항목(구성·메시지, 엔진 기준표 in_total=false) · none: 측정 불가
export type ItemTone = 'warn' | 'good' | 'partial' | 'reference' | 'none';

export interface ItemStatus {
  tone: ItemTone;
  chip: string; // 예 '기준 밖 1개', '모두 기준 안', '일부만 측정', '참고용', '측정 불가'
}

// 위에서부터 먼저 맞는 것 하나:
// 1. 점수가 없으면 '측정 불가'  2. 총점에 안 넣는 항목이면 '참고용' (기준 밖이 있어도 노랗게 안 칠함)
// 3. 기준 밖 지표가 있으면 '기준 밖 n개'  4. 못 잰 지표가 있으면 '일부만 측정' — 엔진은 잰 비중이 절반 이상이면 점수를 내서,
//    나머지가 기준 안이라고 초록으로 칠하면 다 잰 것처럼 보임 (인서 님 #105 리뷰 2번)  5. 그 밖은 '모두 기준 안'
export function pickItemStatus(item: ReportItem): ItemStatus {
  if (item.score100 === null) return { tone: 'none', chip: '측정 불가' };
  if (!item.inTotal) return { tone: 'reference', chip: '참고용' };
  const outside = item.metrics.filter((metric) => !metric.inRange).length;
  if (outside > 0) return { tone: 'warn', chip: `기준 밖 ${outside}개` };
  if (item.unmeasured.length > 0) return { tone: 'partial', chip: '일부만 측정' };
  return { tone: 'good', chip: '모두 기준 안' };
}

// 항목 카드 맨 아래 문장: AI 코치 한마디 + 팁, 그리고 총점에서 뺀 이유 · 못 잰 지표
export function itemNote(item: ReportItem): string | null {
  const observableOnly = ['tone_manner', 'confidence', 'structure'].includes(item.key);
  const parts = observableOnly ? [] : [item.comment, item.tip];
  if (item.score100 === null) {
    parts.push('이 항목은 측정 근거가 부족해요.');
  } else {
    if (!item.inTotal) parts.push('총점에는 넣지 않는 참고용 항목이에요.');
  }
  if (item.unmeasured.length > 0) parts.push(`재지 못한 지표: ${item.unmeasured.join(', ')}`);
  const note = parts.filter((part) => part !== null && part !== '').join(' ');
  return note === '' ? null : note;
}

// 영상 다시 보기 제목 옆 발표 시간 칩 — 제한 시간을 넘기면 빨간 칩 (11/23 회의: 시간 초과는 빨간 글씨)
// null이면 칩 안 보임 (발표 시간을 모름)
export function pickTimeChip(
  header: ReportHeader,
): { tone: 'bad' | 'good' | 'neutral'; text: string } | null {
  if (header.durationSec === null) return null;
  const spentSec = Math.round(header.durationSec);
  const spent = `발표 ${formatClock(spentSec)}`;
  if (header.presentationMinutes === null) return { tone: 'neutral', text: spent }; // 제한 시간을 안 정한 제안
  const overSec = spentSec - header.presentationMinutes * 60;
  if (overSec > 0) return { tone: 'bad', text: `${spent} · ${formatDuration(overSec)} 초과` };
  if (overSec === 0) return { tone: 'good', text: `${spent} · 딱 맞음` };
  return { tone: 'good', text: `${spent} · ${formatDuration(-overSec)} 남음` };
}

// 내 말버릇 카드의 한 줄 — “그래서” 대본에는 2번 ··· 18번
export interface HabitRow {
  key: string;
  text: string; // 큰 글씨 (따옴표 안)
  hint: string; // 옆 작은 글씨
  value: string; // 오른쪽 숫자
}

const MAX_HABIT_ROWS = 3; // 피그마 카드 높이에 맞춘 줄 수

// 줄 고르기: 종류마다 가장 많이 쓴 것 하나씩(문장 시작 말 → 자주 쓴 말 → 같은 말 두 번) 먼저 넣고, 자리가 남으면 나머지를 차례로
// 한 종류가 줄을 다 차지하지 않게 하려고 (예: 문장 시작 말이 5개여도 "자주 쓴 말"이 묻히지 않게)
export function pickHabitRows(habits: ReportHabits): HabitRow[] {
  const groups: HabitRow[][] = [
    habits.openers.map((opener, index) => ({
      key: `opener-${index}`,
      text: opener.word ?? '',
      hint: `대본에는 ${opener.scriptCount}번`,
      value: `${opener.count}번`,
    })),
    habits.phrases.map((phrase, index) => ({
      key: `phrase-${index}`,
      text: phrase.text ?? '',
      hint: '자주 씀',
      value: phrase.perMin === null ? `${phrase.count}번` : `분당 ${phrase.perMin}번`,
    })),
    habits.repeats.map((repeat, index) => ({
      key: `repeat-${index}`,
      text: `${repeat.word ?? ''} ${repeat.word ?? ''}`,
      hint: '같은 말 두 번',
      value: `${repeat.count}번`,
    })),
  ];
  const firsts = groups.flatMap((group) => group.slice(0, 1));
  const rest = groups.flatMap((group) => group.slice(1));
  return [...firsts, ...rest].filter((row) => row.text.trim() !== '').slice(0, MAX_HABIT_ROWS);
}

// 말끝 막대: '~니다' · '~요' · 그 밖의 비율(%, 합이 100이 되게 마지막 칸에서 맞춤). 문장이 없으면 null
export function endingShares(
  endings: NonNullable<ReportHabits['endings']>,
): { nida: number; yo: number; other: number } | null {
  const total = endings.nida + endings.yo + endings.other;
  if (total === 0) return null;
  const nida = Math.round((endings.nida / total) * 100);
  const yo = Math.round((endings.yo / total) * 100);
  return { nida, yo, other: Math.max(0, 100 - nida - yo) }; // 반올림 때문에 합이 101이 되지 않게
}

// ── 다음 연습 배너 ──

// 구간 지적 code → 배너 칩에 쓸 짧은 말 (엔진 report_json 형식 2절 code 목록)
const FOCUS_LABEL: Record<string, string> = {
  FAST_SPEECH: '말 빠르기',
  SLOW_SPEECH: '말 느림',
  FILLER: '군말 줄이기',
  MID_PAUSE: '중간 멈춤',
  LONG_SILENCE: '긴 침묵',
  GAZE_AWAY: '청중 보기',
  SLIDE_STARE: '슬라이드만 보기',
  FACE_TOUCH: '얼굴 만지기',
  BODY_SWAY: '몸 흔들림',
  QUIET_VOICE: '목소리 크기',
  TRAILING_DROP: '말끝 흐림',
};

const MAX_FOCUS = 3; // 피그마 배너의 칩 수

export interface NextFocus {
  title: string; // 큰 글씨 한 줄
  chips: string[]; // 예 ['7장 · 말 빠르기', '빠뜨린 메시지 · 보안 인증']
}

// 이 장(또는 장 없이 전체)에서 가장 많이 나온 고칠 점의 짧은 말. 모르는 code뿐이면 null
function topFocusLabel(alerts: ReportAlert[]): string | null {
  const counts = new Map<string, number>();
  for (const alert of alerts) {
    if (alert.type !== 'improve' || alert.code === null || !(alert.code in FOCUS_LABEL)) continue;
    counts.set(alert.code, (counts.get(alert.code) ?? 0) + 1);
  }
  let top: string | null = null;
  for (const [code, count] of counts) {
    if (top === null || count > (counts.get(top) ?? 0)) top = code; // 같으면 먼저 나온 것 (Map은 넣은 순서를 지킴)
  }
  return top === null ? null : FOCUS_LABEL[top];
}

// 배너 "다음 연습 · n회차"의 n = 이 제안의 마지막 회차 번호 + 1 (서버 AttemptService.nextAttemptNo와 같은 규칙)
// 지난 회차 리포트를 볼 때도 맞게 하려고 지금 보는 회차 번호가 아니라 회차 목록으로 셈. 목록을 아직 못 받았으면 null
export function nextAttemptNo(attempts: AttemptSummary[] | undefined): number | null {
  if (attempts === undefined) return null;
  return attempts.reduce((last, attempt) => Math.max(last, attempt.attemptNo), 0) + 1;
}

// 다음 연습 후보 장. 같은 장으로 돌아가 두 번 나온 구간은 하나로 합침
interface FocusSlide {
  page: number | null; // 몇 쪽인지 모르는 구간이면 null
  startSec: number | null; // 처음 나온 구간의 시작 시각 — 쪽을 모를 때 이 시각으로 부름
  order: number; // 처음 나온 구간의 순서 (고칠 점 수가 같을 때 앞선 것 먼저)
  improveCount: number; // 합친 구간들의 고칠 점 수 합
}

// 고칠 점이 있는 장만, 쪽 번호가 같으면 합침. 쪽을 모르는 구간은 서로 같은 장인지 알 수 없어 합치지 않음
export function groupFocusSlides(slides: ReportSlideSpan[]): FocusSlide[] {
  const byPage = new Map<number, FocusSlide>();
  const unknown: FocusSlide[] = [];
  for (const slide of slides) {
    if (slide.improveCount === 0) continue;
    const focus = {
      page: slide.page,
      startSec: slide.startSec,
      order: slide.order,
      improveCount: slide.improveCount,
    };
    if (slide.page === null) {
      unknown.push(focus);
      continue;
    }
    const same = byPage.get(slide.page);
    if (same) same.improveCount += slide.improveCount;
    else byPage.set(slide.page, focus);
  }
  return [...byPage.values(), ...unknown];
}

// 보여 줄 때는 장 번호 순, 모르는 장은 뒤로
function byPage(a: FocusSlide, b: FocusSlide): number {
  return (a.page ?? Infinity) - (b.page ?? Infinity) || a.order - b.order;
}

// 배너에서 장을 부르는 말: 쪽을 알면 "7장", 모르면 그 구간이 시작한 시각 "03:20 구간" ("?장"으로 보이지 않게, 수정사항 #28)
// 시각도 모르면(말하지 않고 넘긴 장) 장 순서로 "3번째 장" — 둘 이상 뽑혀도 이름이 겹치지 않게 (#259 인서 님)
export function focusName(slide: {
  page: number | null;
  startSec: number | null;
  order: number;
}): string {
  if (slide.page !== null) return `${slide.page}장`;
  if (slide.startSec !== null) return `${formatClock(Math.floor(slide.startSec))} 구간`;
  return `${slide.order}번째 장`;
}

// 배너 "다음 연습 · 4회차 / 7장 · 11장 · 13장만 다시 신경 쓰면 돼요"
// 1. 고칠 점이 많은 장 최대 3개 (같은 장은 합쳐서 셈, 장 번호 순으로 보여 줌). 칩 = "n장 · 그 장에서 가장 많은 고칠 점"
// 2. 자리가 남으면 빠뜨린 메시지 하나 (어느 장인지는 엔진이 아직 안 줌)
// 3. 장 구분이 없으면 전체에서 가장 많은 고칠 점 하나로
export function pickNextFocus(report: ReportView): NextFocus {
  const slides = groupFocusSlides(report.slideTimeline?.slides ?? [])
    .sort((a, b) => b.improveCount - a.improveCount || a.order - b.order)
    .slice(0, MAX_FOCUS)
    .sort(byPage);
  const name = focusName;

  const chips = slides.map((slide) => {
    // 구간 지적의 slide는 엔진의 n이라, 쪽을 모르는 구간에선 쪽 번호가 아님 → 그때는 개수만
    const label =
      slide.page === null
        ? null
        : topFocusLabel(report.alerts.filter((alert) => alert.slide === slide.page));
    return `${name(slide)} · ${label ?? `고칠 점 ${slide.improveCount}개`}`;
  });
  const missed = report.evidence.messages?.missed[0]?.text;
  if (chips.length < MAX_FOCUS && missed) chips.push(`빠뜨린 메시지 · ${missed}`);

  if (slides.length > 0) {
    return {
      title: `${slides.map(name).join(' · ')}만 다시 신경 쓰면 돼요`,
      chips,
    };
  }
  const overall = topFocusLabel(report.alerts);
  if (overall !== null)
    return { title: `${overall}부터 다시 신경 써 봐요`, chips: [overall, ...chips] };
  if (chips.length > 0) return { title: '빠뜨린 메시지부터 챙겨 봐요', chips };
  return { title: '이번처럼만 하면 돼요', chips: [] };
}

// "PDF로 저장"할 때 파일 이름이 될 문서 제목 (usePrintTitle). 브라우저가 끝에 .pdf를 붙임
// 예: header = { attemptNo: 3, proposalTitle: 'AI 상담 플랫폼 구축', rehearsedAt: '2026-11-28T14:20:00' }
//   → '발표 리포트_AI 상담 플랫폼 구축_3회차_1128'
// 규칙
//   1. 조각 순서: '발표 리포트' · 제안 제목 · 'n회차' · 연습한 날(MMDD) 을 '_'로 이음. 연습한 날이 null이면 날짜 조각 빼기
//   2. 제안 제목에 파일 이름으로 못 쓰는 글자(\ / : * ? " < > |)가 있으면 공백 하나로 바꾸고, 공백이 여러 개면 하나로, 앞뒤 공백 빼기
//      (Chrome은 알아서 바꿔 주지만 브라우저마다 달라서 직접 정리)
//   3. 정리하고 나니 제목이 빈 글자면 제목 조각도 빼기
// 파일 이름에 못 쓰는 글자(\ / : * ? " < > |)를 빈칸으로, 빈칸은 하나로
export function fileSafeTitle(title: string): string {
  return title
    .replace(/[\\/:*?"<>|]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function printTitle(header: ReportHeader): string {
  const title = fileSafeTitle(header.proposalTitle);
  const day =
    header.rehearsedAt === null ? '' : formatMonthDay(header.rehearsedAt).replace('.', '');
  // 조각을 따로 두고 빈 조각만 뺀 뒤 이음 → 날짜·제목이 없을 때 '_'가 겹치거나 끝에 남지 않음
  return ['발표 리포트', title, `${header.attemptNo}회차`, day]
    .filter((part) => part !== '')
    .join('_');
}

// 숫자 대조 한 줄의 칩. 엔진 kind는 글자 그대로 옴 (형식 1.7에서 보류 값 3개가 늘어남, 엔진 #126)
// '틀림'(우리 문서와 다름) 빨강 / '질문 나올 수 있음'(RFP와 다름) 노랑
// 그 밖 = 보류("확인해 보세요", "고쳐 말함 — 확인해 보세요", "판정 불가 — 사람 확인"): 받아 적기 오류이거나 바로 고쳐 말한 것일 수 있어
// 빨강·노랑 대신 회색. 칩이 길어지지 않게 "—" 앞만 ("고쳐 말함", "판정 불가")
export interface NumberKindChip {
  tone: 'bad' | 'warn' | 'neutral';
  text: string;
}

export function numberKindChip(kind: string): NumberKindChip {
  if (kind === '틀림') return { tone: 'bad', text: kind };
  if (kind === '질문 나올 수 있음') return { tone: 'warn', text: kind };
  return { tone: 'neutral', text: kind.split('—')[0].trim() };
}

// AI 코치 대화창이 비어 있을 때 보여 주는 예시 질문 (누르면 바로 물음). 리포트로 답할 수 있는 질문만
export const COACH_SUGGESTIONS = [
  '어디를 먼저 고치면 좋을까요?',
  '말이 빨랐던 곳은 어디예요?',
  '빠뜨린 메시지를 어떻게 넣으면 좋을까요?',
];

export function usesFiveItemTotal(rubricVersion: string | null): boolean {
  return rubricVersion?.split('+')[0] === '1.4';
}

export function fiveItemBasisText(score: ReportScore): string {
  const detail = score.total100 === null ? '종합점수 보류' : '각 항목 20%';
  return `${score.basisUsed}/5개 측정 · ${detail}`;
}

export function reportScoreLabel(items: ReportItem[], rubricVersion: string | null): string {
  if (usesFiveItemTotal(rubricVersion)) return '발표 종합점수';
  // 과거 기준표에서는 시선·톤앤매너도 총점에 포함됐다.
  return items.some((item) => item.inTotal) &&
    items.every((item) => !item.inTotal || ['speech_rate', 'delivery'].includes(item.key))
    ? '말하기 점수'
    : '발표 점수';
}
