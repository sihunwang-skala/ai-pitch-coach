// pages/ProposalHome/homeRules.ts — 제안 홈에서 "무엇을 어떻게 보여 줄지" (서버는 숫자만 줌)
// 화면(ProposalHomePage)과 나눠 둠: 문구·배지 규칙만 바꿔도 화면은 그대로
import { paths } from '@/paths';
import type { BadgeLevel, HomeAttempt, HomeTodoTarget, ProposalHomeView } from '@/types/api';
import { formatClock, formatDuration } from '@/utils/duration';

export interface HomeStep {
  label: string;
  note: string; // 단계 이름 옆 한 줄
  state: 'done' | 'current' | 'todo';
}

export interface HomeMetric {
  label: string;
  value: string;
  badge: { level: BadgeLevel | null; text: string }; // level null = 회색
  trend: number[] | null; // 회차별 막대 높이 0~1. 끝난 회차가 없으면 null
  trendLabel: string;
}

export interface HomeTimeBar {
  label: string; // '1회차'
  time: string; // '18:40'
  ratio: number; // 막대 높이 0~1
}

// 할 일 버튼 → 갈 화면
export function todoPath(target: HomeTodoTarget, proposalId: number): string {
  if (target === 'DOCUMENTS') return paths.documents(proposalId);
  if (target === 'REHEARSAL') return paths.rehearsal(proposalId);
  return paths.qa(proposalId);
}

// 히어로 아래 한 줄
export function homeSummary(home: ProposalHomeView): string {
  const count = home.attempts.length;
  if (count === 0) {
    return home.analyzing
      ? '첫 리허설을 분석하고 있어요. 끝나면 무엇을 고칠지 알려 드려요.'
      : '아직 연습 전이에요. 아래 순서대로 시작해 보세요.';
  }
  return `${count}번 연습했어요. 아래 순서대로 한 번 더 다듬어 보세요.`;
}

// 4단계: ① 자료 올리기 ② 발표 스크립트(선택) ③ 발표 리허설 ④ 질의응답 연습
// 지금 단계(current) = 꼭 해야 하는 단계(①·③) 중 아직 안 한 첫 단계, 둘 다 했으면 ④. 스크립트는 선택이라 지금 단계가 되지 않음
export function homeSteps(home: ProposalHomeView): HomeStep[] {
  const latest = home.attempts.at(-1);
  const slidesDone = home.slidesUploaded;
  const rehearsalDone = latest !== undefined;
  const current = !slidesDone ? 0 : !rehearsalDone ? 2 : 3;
  const state = (index: number, done: boolean): HomeStep['state'] =>
    done ? 'done' : index === current ? 'current' : 'todo';

  return [
    {
      label: '자료 올리기',
      note: !slidesDone
        ? '발표 자료를 올려 주세요'
        : home.slidePageCount
          ? `발표 자료 ${home.slidePageCount}장`
          : '발표 자료 올림',
      state: state(0, slidesDone),
    },
    { label: '발표 스크립트', note: '선택', state: 'todo' },
    {
      label: '발표 리허설',
      note: home.analyzing
        ? '분석 중'
        : latest
          ? `${latest.attemptNo}회차 분석 완료`
          : '아직 안 함',
      state: state(2, rehearsalDone),
    },
    {
      label: '질의응답 연습',
      note: rehearsalDone ? '연습할 수 있어요' : '리허설을 1번 끝내면 열려요',
      state: state(3, false), // 질의응답 결과는 아직 홈에 안 옴 → 완료로 표시하지 않음
    },
  ];
}

// 회차별 값 → 막대 높이 (가장 큰 값 = 1). 값이 없는 회차는 0
function ratios(values: (number | null)[]): number[] {
  const max = Math.max(...values.map((value) => value ?? 0));
  return values.map((value) => (max > 0 && value !== null ? value / max : 0));
}

function trendLabel(attempts: HomeAttempt[]): string {
  if (attempts.length === 0) return ''; // 배지가 이미 '연습 전'
  const first = attempts[0].attemptNo;
  const last = attempts[attempts.length - 1].attemptNo;
  return first === last ? `${last}회차` : `${first} – ${last}회차`;
}

// 카드 4개: 꼭 전달할 메시지 · 발표 시간 · 군말 · 질의응답
export function homeMetrics(home: ProposalHomeView): HomeMetric[] {
  const { attempts } = home;
  const latest = attempts.at(-1);
  const label = trendLabel(attempts);
  const hasAttempts = attempts.length > 0;

  // 꼭 전달할 메시지
  let messages: HomeMetric;
  if (latest?.messagesTotal == null || latest.messagesDelivered === null) {
    messages = {
      label: '꼭 전달할 메시지',
      value: '–',
      badge: { level: null, text: hasAttempts ? '메시지 없이 분석' : '연습 전' },
      trend: null,
      trendLabel: label,
    };
  } else {
    const missed = latest.messagesTotal - latest.messagesDelivered;
    messages = {
      label: '꼭 전달할 메시지',
      value: `${latest.messagesDelivered} / ${latest.messagesTotal}`,
      badge:
        missed > 0
          ? { level: 'BAD', text: `빠짐 ${missed}` }
          : { level: 'GOOD', text: '모두 말함' },
      trend: attempts.map((attempt) =>
        attempt.messagesTotal ? (attempt.messagesDelivered ?? 0) / attempt.messagesTotal : 0,
      ),
      trendLabel: label,
    };
  }

  // 발표 시간 vs 제한
  const spentSec = latest?.durationSec == null ? null : Math.round(latest.durationSec);
  const limitSec = home.presentationMinutes === null ? null : home.presentationMinutes * 60;
  let timeBadge: HomeMetric['badge'] = { level: null, text: hasAttempts ? '제한 없음' : '연습 전' };
  if (spentSec !== null && limitSec !== null) {
    timeBadge =
      spentSec > limitSec
        ? { level: 'BAD', text: `${formatDuration(spentSec - limitSec)} 초과` }
        : { level: 'GOOD', text: '제한 안' };
  }
  const time: HomeMetric = {
    label: '발표 시간',
    value: spentSec === null ? '–' : formatClock(spentSec),
    badge: timeBadge,
    trend: hasAttempts ? ratios(attempts.map((attempt) => attempt.durationSec)) : null,
    trendLabel: label,
  };

  // 군말
  const filler: HomeMetric = {
    label: '군말',
    value: latest?.fillerCount == null ? '–' : `${latest.fillerCount}회`,
    badge:
      latest?.fillerInRange == null
        ? { level: null, text: hasAttempts ? '측정 안 됨' : '연습 전' }
        : latest.fillerInRange
          ? { level: 'GOOD', text: '범위 안' }
          : { level: 'WARN', text: '범위 밖' },
    trend: hasAttempts ? ratios(attempts.map((attempt) => attempt.fillerCount)) : null,
    trendLabel: label,
  };

  // 질의응답 — 연습 결과가 아직 홈 API에 없음 (질의응답 리포트를 만들 때 채움)
  const qa: HomeMetric = {
    label: '질의응답',
    value: '–',
    badge: { level: null, text: '준비 중' },
    trend: null,
    trendLabel: '',
  };

  return [messages, time, filler, qa];
}

// 회차별 발표 시간 막대 (최근 5회차)
const MAX_TIME_BARS = 5;

export function homeTimeBars(home: ProposalHomeView): HomeTimeBar[] {
  const recent = home.attempts
    .filter((attempt) => attempt.durationSec !== null)
    .slice(-MAX_TIME_BARS);
  const shares = ratios(recent.map((attempt) => attempt.durationSec));
  return recent.map((attempt, index) => ({
    label: `${attempt.attemptNo}회차`,
    time: formatClock(Math.round(attempt.durationSec ?? 0)),
    ratio: shares[index],
  }));
}

// 회차별 발표 시간(초, 반올림, 회차 순) → 막대 아래 줄 앞에 붙는 흐름 한 마디. 끝에 공백 하나 (뒤 문장과 이어 붙임)
// 예: [600, 560, 520] → '회차마다 줄고 있어요. '
// TODO(승민): 규칙 채우기 (#115 리뷰 4 — 지금은 처음·마지막만 비교해서, 같아도 "길어졌어요", 중간에 늘어도 "회차마다 줄고")
//   1. 회차가 2개 미만이면 '' (비교할 게 없음)
//   2. 모든 회차가 바로 앞 회차보다 짧으면 → '회차마다 줄고 있어요. '
//   3. 그렇지 않고 마지막이 처음보다 짧으면 → '처음보다 줄었어요. '
//   4. 마지막이 처음보다 길면 → '처음보다 길어졌어요. '
//   5. 마지막과 처음이 같으면 → '처음과 같아요. '
//   힌트: "모든 이웃 쌍이 줄었나"는 secs.every((sec, i) => i === 0 || …)로 한 줄
export function timeTrend(secs: number[]): string {
  // 임시 — 지금 동작 그대로. 위 규칙대로 바꾸기
  if (secs.length < 2) return '';
  return secs[secs.length - 1] < secs[0] ? '회차마다 줄고 있어요. ' : '처음보다 길어졌어요. ';
}

// 막대 아래 한 줄
export function homeTimeNote(home: ProposalHomeView): string {
  const timed = home.attempts.filter((attempt) => attempt.durationSec !== null);
  if (timed.length === 0) return '리허설을 하면 회차별 발표 시간이 여기에 쌓여요.';
  const lastSec = Math.round(timed[timed.length - 1].durationSec ?? 0);
  const limitSec = home.presentationMinutes === null ? null : home.presentationMinutes * 60;
  const trend = timeTrend(timed.map((attempt) => Math.round(attempt.durationSec ?? 0)));
  if (limitSec === null) return `${trend}제안에 발표 시간을 정하면 제한과 비교해 드려요.`.trim();
  const last = timed[timed.length - 1].attemptNo;
  return lastSec > limitSec
    ? `${trend}${last}회차는 제한보다 ${formatDuration(lastSec - limitSec)} 길었어요.`
    : `${trend}${last}회차는 제한 안에 끝났어요.`;
}

// "제한 15:00" 배지
export function homeLimitText(home: ProposalHomeView): string {
  return home.presentationMinutes === null
    ? '제한 없음'
    : `제한 ${formatClock(home.presentationMinutes * 60)}`;
}
