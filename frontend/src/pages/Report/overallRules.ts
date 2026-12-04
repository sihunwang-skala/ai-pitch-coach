// pages/Report/overallRules.ts — 리포트 요약 규칙: 구간 지적(alerts)·말버릇·시간으로 고칠 점을 많은 것부터 (12/3 멘토링: "무엇을 고칠지 짧고 직설적으로")
// 리포트 첫 화면(coachingRules)이 엔진 장면이 없는 회차(옛 리포트 포함)에 이 규칙을 세 장 안에서 씀 (작업 명세 F3)
// 전략별 평가(strategyVerdict)는 화면에서 뺌(W-F2) — 유형별 기준은 상세의 확인 항목으로. 함수는 글자만 복사(#315)용으로 남김
import type { PresentationStrategy, ReportAlert, ReportView } from '@/types/api';
import { usesFiveItemTotal } from './reportRules';
import { formatDuration } from '@/utils/duration';

export type VerdictTone = 'bad' | 'warn' | 'good' | 'neutral';

export interface VerdictLine {
  key: string;
  tone: VerdictTone;
  tag: string; // 칩 글자 (예 '말', '시선·행동', '숫자')
  text: string; // 무엇이 문제인지 — 직설적으로
  fix: string | null; // 그래서 어떻게 할지. 없으면 null
}

export interface Verdict {
  headline: string; // 맨 위 한 줄
  lines: VerdictLine[];
}

const MAX_LINES = 5; // 많이 걸린 것부터 (첫 화면은 이 중 세 장까지)

interface CodeRule {
  tag: '말' | '시선·행동';
  text: (count: number) => string;
  fix: string;
}

// 구간 지적 code → 문장 (엔진 report_json 2절 code 목록, reportRules.ts FOCUS_LABEL과 같은 목록)
const CODE_RULES: Record<string, CodeRule> = {
  FAST_SPEECH: {
    tag: '말',
    text: (n) => `말이 빨라서 ${n}번 걸렸어요. 듣는 쪽은 따라오다 포기해요.`,
    fix: '숫자와 결론 바로 앞에서 한 박자 쉬세요.',
  },
  SLOW_SPEECH: {
    tag: '말',
    text: (n) => `말이 늘어지는 구간이 ${n}번이에요. 듣는 쪽은 자신이 없다고 느껴요.`,
    fix: '문장을 짧게 끊고 속도를 올리세요.',
  },
  FILLER: {
    tag: '말',
    text: (n) => `'음·어' 같은 군말이 ${n}번 나왔어요. 듣는 쪽은 준비가 덜 됐다고 느껴요.`,
    fix: '군말이 나올 자리에서는 그냥 입을 닫고 쉬세요.',
  },
  MID_PAUSE: {
    tag: '말',
    text: (n) => `문장 중간에서 길게 ${n}번 멈췄어요. 대본을 떠올리는 것처럼 들려요.`,
    fix: '끊을 거면 문장 끝에서 끊으세요.',
  },
  LONG_SILENCE: {
    tag: '말',
    text: (n) => `긴 침묵이 ${n}번 있었어요. 듣는 쪽은 막힌 걸로 받아들여요.`,
    fix: '장마다 첫 문장을 입에 붙여 두세요.',
  },
  QUIET_VOICE: {
    tag: '말',
    text: (n) => `목소리가 작아진 구간이 ${n}번이에요. 뒷줄에는 안 들려요.`,
    fix: '문장 끝까지 같은 크기로 밀어붙이세요.',
  },
  TRAILING_DROP: {
    tag: '말',
    text: (n) => `말끝이 ${n}번 흐려졌어요. 결론이 약해 보여요.`,
    fix: "'~입니다'의 '다'까지 또렷하게 말하세요.",
  },
  GAZE_AWAY: {
    tag: '시선·행동',
    text: (n) =>
      `시선이 청중을 오래 벗어난 구간이 ${n}번이에요. 눈을 안 맞추면 말에 힘이 안 실려요.`,
    fix: '장마다 첫 문장과 마지막 문장은 정면을 보고 말하세요.',
  },
  SLIDE_STARE: {
    tag: '시선·행동',
    text: (n) => `슬라이드 쪽을 오래 본 구간이 ${n}번이에요. 청중에게는 읽어 주는 발표로 보여요.`,
    fix: '슬라이드는 가리킬 때만 보고, 말은 청중을 보고 하세요.',
  },
  FACE_TOUCH: {
    tag: '시선·행동',
    text: (n) => `얼굴을 ${n}번 만졌어요. 보는 쪽은 긴장했다고 읽어요.`,
    fix: '손은 허리 높이에 두고, 가리킬 때만 쓰세요.',
  },
  BODY_SWAY: {
    tag: '시선·행동',
    text: (n) => `몸이 ${n}번 흔들렸어요. 보는 사람이 산만해져요.`,
    fix: '발을 어깨너비로 벌리고 고정하세요.',
  },
};

// 고칠 점(improve) 구간을 code별로 셈 — 많이 나온 것부터 (같으면 먼저 나온 것)
function countImproveCodes(alerts: ReportAlert[]): [string, number][] {
  const counts = new Map<string, number>();
  for (const alert of alerts) {
    if (alert.type !== 'improve' || alert.code === null || !(alert.code in CODE_RULES)) continue;
    counts.set(alert.code, (counts.get(alert.code) ?? 0) + 1);
  }
  return [...counts].sort((a, b) => b[1] - a[1]);
}

// 제한 시간을 넘긴 초. 모르면 null, 안 넘겼으면 0 이하
// 엔진 time.over_sec(녹화 앞 점검 대화를 뺀 길이 기준)을 먼저 씀. 옛 리포트면 영상 길이로 셈 (#305 은주 님)
// ※ over_sec는 분석할 때의 제한 시간 기준, 영상 제목 옆 시간 칩(pickTimeChip)은 지금 제안 정보 기준이라 분석 뒤 발표 시간을 바꾸면 둘이 다를 수 있음 (#305 승민 님)
function overSeconds(report: ReportView): number | null {
  const { durationSec, presentationMinutes } = report.header;
  // 예전 백엔드는 이 칸을 안 줌(undefined) — 프론트·백엔드가 따로 배포되니 없으면 예전 계산으로 (#305 지원 님)
  const overSec = report.header.overSec ?? null;
  if (overSec !== null) return Math.round(overSec);
  if (durationSec === null || presentationMinutes === null) return null;
  return Math.round(durationSec) - presentationMinutes * 60;
}

// 맨 위 한 줄. hasBad: 빨간 줄(시간 초과 등)이 있으면 높은 점수여도 '이대로 들어가도 된다'고 하지 않음
// (총점은 잰 항목 평균이라 올린 영상이면 발화 속도·전달력 두 개뿐일 수 있음, #305 은주 님)
function headlineOf(report: ReportView, hasBad: boolean): string {
  const total100 = report.score.total100;
  if (total100 === null) {
    // 엔진이 총점을 보류한 이유가 있으면 그대로 (말소리가 30초보다 짧음 등). 없으면 원인을 단정하지 않음
    // 예전 백엔드는 이 칸을 안 줌(undefined) → 이유 없음으로 (#305 지원 님)
    const holdMessage = report.header.scoreHoldMessage ?? null;
    return holdMessage !== null
      ? `${holdMessage}. 총점은 보류했어요.`
      : '점수를 낼 만큼 재지 못했어요. 아래 걸린 것부터 보세요.';
  }
  if (usesFiveItemTotal(report.header.rubricVersion)) {
    return `다섯 항목의 평균은 ${total100}점이에요. 항목별 근거와 다시 연습할 장면을 확인하세요.`;
  }
  if (total100 >= 85 && !hasBad) return '이대로 들어가도 됩니다. 남은 건 자잘한 버릇뿐이에요.';
  if (total100 >= 70) return '들을 만은 해요. 그런데 심사위원을 확신시킬 수준은 아니에요.';
  if (total100 >= 50) return '지금 이대로면 내용보다 전달에서 먼저 깎여요.';
  return '발표 전에 아래 것부터 고쳐야 해요.';
}

// 시선·행동(confidence 항목)을 재지 못했는지 — 얼굴을 못 잡은 회차를 '걸린 게 없다'로 보이지 않게 (#305 은주 님)
function isMotionUnmeasured(report: ReportView): boolean {
  const confidence = report.items.find((item) => item.key === 'confidence');
  return confidence === undefined || confidence.score100 === null;
}

function timeLine(report: ReportView): VerdictLine | null {
  const over = overSeconds(report);
  if (over === null || over <= 0) return null;
  return {
    key: 'time',
    tone: 'bad',
    tag: '시간',
    text: `제한 시간을 ${formatDuration(over)} 넘겼어요. 실제 발표에서는 결론을 말하기 전에 끊겨요.`,
    fix: '장별 시간에서 가장 긴 장부터 줄이세요.',
  };
}

function hedgeLine(report: ReportView, text: string): VerdictLine | null {
  const endings = report.evidence.habits?.endings;
  if (endings === undefined || endings === null || !endings.hedgeFlag) return null;
  return {
    key: 'hedge',
    tone: 'warn',
    tag: '말',
    text: `'~것 같습니다'를 ${endings.hedgeCount}번 썼어요. ${text}`,
    fix: "'~입니다', '~하겠습니다'로 끊으세요.",
  };
}

export function deliveryVerdict(report: ReportView): Verdict {
  const lines: VerdictLine[] = [];
  const time = timeLine(report);
  if (time !== null) lines.push(time);
  for (const [code, count] of countImproveCodes(report.alerts)) {
    const rule = CODE_RULES[code];
    lines.push({
      key: code,
      tone: count >= 3 ? 'bad' : 'warn',
      tag: rule.tag,
      text: rule.text(count),
      fix: rule.fix,
    });
  }
  const hedge = hedgeLine(report, '듣는 쪽은 확신이 없다고 느껴요.');
  if (hedge !== null) lines.push(hedge);

  // 구간 지적이 없는데 기준 밖 지표가 있으면 그 지표로 (가장 먼 것부터, 엔진 순서)
  if (lines.length === 0) {
    for (const metric of report.metricRange.outside.slice(0, 2)) {
      lines.push({
        key: `metric-${metric.metric ?? metric.label}`,
        tone: 'warn',
        tag: '지표',
        text: `${metric.label ?? '지표'}가 ${metric.valueText ?? '-'}로 기준 밖이에요.`,
        fix: metric.target === null ? null : `기준: ${metric.target}`,
      });
    }
  }

  const hasBad = lines.some((line) => line.tone === 'bad');
  const shown = lines.slice(0, MAX_LINES);
  // 시선·행동을 못 쟀으면 지적이 없어도 '걸린 게 없다'가 아님 — 그 사실을 회색 줄로 (#305 은주 님)
  const unmeasured: VerdictLine | null = isMotionUnmeasured(report)
    ? {
        key: 'motion-unmeasured',
        tone: 'neutral',
        tag: '시선·행동',
        text: '이번 회차는 시선·행동을 재지 못했어요. 얼굴과 상체가 화면에 들어오게 찍어 주세요.',
        fix: null,
      }
    : null;

  if (shown.length === 0) {
    return {
      headline: headlineOf(report, false),
      lines: [
        unmeasured === null
          ? {
              key: 'clean',
              tone: 'good',
              tag: '전체',
              text: '말·시선·행동에서 걸린 게 없어요. 이번 회차는 따로 할 말이 없어요.',
              fix: null,
            }
          : {
              key: 'clean',
              tone: 'good',
              tag: '말',
              text: '말에서는 걸린 게 없어요.',
              fix: null,
            },
        ...(unmeasured === null ? [] : [unmeasured]),
      ],
    };
  }
  return {
    headline: headlineOf(report, hasBad),
    lines: unmeasured === null ? shown : [...shown, unmeasured],
  };
}

// 전략별 평가 — 리포트 화면에서는 뺐고(W-F2), 글자만 복사(exportRules, #315)에서 씀

const STRATEGY_HEADLINE: Record<PresentationStrategy, string> = {
  PERSUASIVE:
    '설득형 발표는 확신과 숫자로 이겨요. 흐린 말 한마디, 틀린 숫자 하나가 바로 감점이에요.',
  ENGAGEMENT: '참여형 발표는 청중을 보고, 숨 쉴 틈을 주고, 말을 걸어야 해요.',
  CORPORATE: '기업 발표는 정확한 숫자, 지킨 시간, 단정한 말투가 전부예요.',
};

function missedMessageLines(report: ReportView, why: string): VerdictLine[] {
  const messages = report.evidence.messages;
  if (messages === null || messages.total === 0) {
    return [
      {
        key: 'messages-none',
        tone: 'neutral',
        tag: '메시지',
        text: '꼭 전달할 메시지가 없거나 판정하지 못해서 핵심을 말했는지는 못 봤어요.',
        fix: '자료 올리기에서 핵심 키워드를 정해 두세요.',
      },
    ];
  }
  if (messages.missed.length === 0) {
    return [
      {
        key: 'messages-ok',
        tone: 'good',
        tag: '메시지',
        text: `꼭 전달할 메시지 ${messages.total}개를 다 말했어요.`,
        fix: null,
      },
    ];
  }
  const first = messages.missed[0].text;
  return [
    {
      key: 'messages-missed',
      tone: 'bad',
      tag: '메시지',
      text: `꼭 전달할 메시지 ${messages.total}개 중 ${messages.missed.length}개를 빠뜨렸어요${
        first === null ? '' : ` ('${first}' 등)`
      }. ${why}`,
      fix: '빠뜨린 메시지를 그 장의 첫 문장으로 올리세요.',
    },
  ];
}

function numberLines(report: ReportView, why: string): VerdictLine[] {
  const numbers = report.evidence.numbers;
  if (numbers === null) {
    return [
      {
        key: 'numbers-none',
        tone: 'neutral',
        tag: '숫자',
        text: '제안서·RFP 없이 분석해서 숫자가 맞는지는 못 봤어요.',
        fix: null,
      },
    ];
  }
  const wrong = numbers.mismatches.filter((mismatch) => mismatch.kind === '틀림').length;
  if (wrong === 0) {
    return [
      {
        key: 'numbers-ok',
        tone: 'good',
        tag: '숫자',
        text:
          numbers.matched > 0
            ? `숫자 ${numbers.matched}개를 문서와 똑같이 말했어요.`
            : '틀리게 말한 숫자는 없어요.',
        fix: null,
      },
    ];
  }
  return [
    {
      key: 'numbers-wrong',
      tone: 'bad',
      tag: '숫자',
      text: `숫자를 ${wrong}번 문서와 다르게 말했어요. ${why}`,
      fix: '틀린 숫자가 나온 장은 대본에 숫자를 그대로 적어 두고 읽으세요.',
    },
  ];
}

// 말끝 비율(%) — 문장이 없으면 null
function endingShare(report: ReportView): { nida: number; yo: number } | null {
  const endings = report.evidence.habits?.endings;
  if (endings === undefined || endings === null) return null;
  const total = endings.nida + endings.yo + endings.other;
  if (total === 0) return null;
  return {
    nida: Math.round((endings.nida / total) * 100),
    yo: Math.round((endings.yo / total) * 100),
  };
}

function codeCount(report: ReportView, code: string): number {
  return report.alerts.filter((alert) => alert.type === 'improve' && alert.code === code).length;
}

function persuasive(report: ReportView): VerdictLine[] {
  const lines = [
    ...missedMessageLines(report, '말하지 않은 건 심사위원 점수표에 안 들어가요.'),
    ...numberLines(report, '수주 발표에서 틀린 숫자 하나면 나머지 말도 안 믿어요.'),
  ];
  const hedge = hedgeLine(report, '설득하는 사람이 확신이 없으면 아무도 안 넘어와요.');
  if (hedge !== null) lines.push({ ...hedge, tone: 'bad' });
  const weakEnd = codeCount(report, 'TRAILING_DROP') + codeCount(report, 'QUIET_VOICE');
  if (weakEnd > 0) {
    lines.push({
      key: 'weak-end',
      tone: 'warn',
      tag: '말',
      text: `목소리가 작아지거나 말끝이 흐려진 구간이 ${weakEnd}번이에요. 설득하는 말에 힘이 빠져요.`,
      fix: '장마다 마지막 문장은 한 톤 올려서 끝내세요.',
    });
  }
  return lines;
}

// 엔진 기준표에서 정면 시선 만점(5점)인 비율. 지표 줄이 없을 때만 씀 (rubric gaze_front_ratio: 0.5 → 1점, 0.85 → 5점)
const GAZE_FULL_RATIO = 0.85;

// 시선이 기준 안인지 — 리포트 지표 표와 같은 판정(엔진 지표 점수 5점 = 기준 안)을 먼저 씀 (#305 은주 님)
function isGazeInRange(report: ReportView, ratio: number): boolean {
  const metric = report.metricRange.metrics.find((item) => item.metric === 'gaze_front_ratio');
  return metric === undefined ? ratio >= GAZE_FULL_RATIO : metric.inRange;
}

function engagement(report: ReportView): VerdictLine[] {
  const lines: VerdictLine[] = [];
  const gaze = report.cards.find((card) => card.key === 'gaze');
  if (gaze !== undefined && gaze.value !== null) {
    const percent = Math.round(gaze.value * 100);
    lines.push(
      isGazeInRange(report, gaze.value)
        ? {
            key: 'gaze',
            tone: 'good',
            tag: '시선',
            text: `청중을 본 시간이 ${percent}%예요. 눈은 충분히 맞추고 있어요.`,
            fix: null,
          }
        : {
            key: 'gaze',
            tone: 'bad',
            tag: '시선',
            text: `청중을 본 시간이 ${percent}%예요. 이 정도로는 청중이 참여할 틈이 안 생겨요.`,
            fix: '질문을 던지거나 예시를 들 때는 반드시 청중을 보세요.',
          },
    );
  }
  const fast = codeCount(report, 'FAST_SPEECH');
  if (fast > 0) {
    lines.push({
      key: 'fast',
      tone: 'warn',
      tag: '말',
      text: `말이 빠른 구간이 ${fast}번이에요. 받아 적거나 생각할 틈이 없어요.`,
      fix: '설명 하나가 끝나면 2초 쉬고 넘어가세요.',
    });
  }
  const share = endingShare(report);
  if (share !== null && share.nida >= 90) {
    lines.push({
      key: 'endings',
      tone: 'warn',
      tag: '말투',
      text: `'~니다'체가 ${share.nida}%예요. 강의가 아니라 보고처럼 딱딱하게 들려요.`,
      fix: "설명할 때는 '~요'체를 섞어 거리를 줄이세요.",
    });
  }
  lines.push({
    key: 'questions',
    tone: 'neutral',
    tag: '참여',
    text: '청중에게 질문을 몇 번 던졌는지는 아직 재지 않아요.',
    fix: null,
  });
  return lines;
}

function corporate(report: ReportView): VerdictLine[] {
  const lines = numberLines(report, '보고 자리에서 숫자가 틀리면 발표 전체가 틀린 게 돼요.');
  const over = overSeconds(report);
  if (over !== null) {
    lines.push(
      over > 0
        ? {
            key: 'time',
            tone: 'bad',
            tag: '시간',
            text: `제한 시간을 ${formatDuration(over)} 넘겼어요. 경영진 보고에서 시간 초과는 준비 부족으로 읽혀요.`,
            fix: '결론부터 말하고, 근거는 장마다 한 줄로 줄이세요.',
          }
        : {
            key: 'time',
            tone: 'good',
            tag: '시간',
            text: '제한 시간 안에 끝냈어요.',
            fix: null,
          },
    );
  }
  const share = endingShare(report);
  if (share !== null && share.yo > 30) {
    lines.push({
      key: 'endings',
      tone: 'warn',
      tag: '말투',
      text: `'~요'체가 ${share.yo}%예요. 경영진 앞에서는 가볍게 들려요.`,
      fix: "'~습니다'로 통일하세요.",
    });
  }
  const filler = codeCount(report, 'FILLER');
  if (filler > 0) {
    lines.push({
      key: 'filler',
      tone: 'warn',
      tag: '말',
      text: `군말이 ${filler}번 나왔어요. 숫자를 말하는 사람이 머뭇거리면 숫자도 의심받아요.`,
      fix: '숫자 앞에서는 군말 대신 한 박자 쉬세요.',
    });
  }
  return lines;
}

// 전략을 안 골랐으면 null → 화면이 '전략을 골라 주세요'를 보여 줌
export function strategyVerdict(
  report: ReportView,
  strategy: PresentationStrategy | null,
): Verdict | null {
  if (strategy === null) return null;
  const lines =
    strategy === 'PERSUASIVE'
      ? persuasive(report)
      : strategy === 'ENGAGEMENT'
        ? engagement(report)
        : corporate(report);
  // 나쁜 것부터 (bad → warn → neutral → good), 같으면 넣은 순서
  const order: Record<VerdictTone, number> = { bad: 0, warn: 1, neutral: 2, good: 3 };
  const sorted = [...lines].sort((a, b) => order[a.tone] - order[b.tone]);
  return { headline: STRATEGY_HEADLINE[strategy], lines: sorted.slice(0, MAX_LINES) };
}
