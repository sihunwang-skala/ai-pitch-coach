// pages/Report/overallRules.ts — 리포트 요약 규칙: 구간 지적(alerts)·말버릇·시간으로 고칠 점을 많은 것부터 (12/3 멘토링: "무엇을 고칠지 짧고 직설적으로")
// 리포트 첫 화면(coachingRules)이 엔진 장면이 없는 회차(옛 리포트 포함)에 이 규칙을 세 장 안에서 씀 (작업 명세 F3)
// 전략별 평가(strategyVerdict)는 W-F2에서 뺌 — 유형별 기준은 그 회차 리포트의 확인 항목(R1·R2·P1·P2)을 상세에서 보여 줌
import type { ReportAlert, ReportView } from '@/types/api';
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
