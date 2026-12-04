import { fiveItemBasisText, reportScoreLabel, usesFiveItemTotal } from './reportRules';
// pages/Report/exportRules.ts — 리포트 내보내기 창에서 "무엇을 넣고, 글자로는 어떻게 쓸지" (화면 없이 계산만)
import type { CompareView, QaAnswerItem, QaReport, ReportAlert, ReportView } from '@/types/api';
import { formatClock } from '@/utils/duration';
import { formatMonthDay, formatTime } from '@/utils/date';
import { toMetricText } from '@/pages/Compare/metricText';
import { type CoachingCard, checkRows, coachingCards, contextLabel } from './coachingRules';
import {
  evaluatorCountsText,
  evaluatorName,
  formatAnswerTime,
  kindLabel,
  totalQuestions,
  verdictCounts,
} from './qaReportRules';
import { fileSafeTitle, pickNextFocus, pickProblems, printTitle } from './reportRules';
import type { ReportWithScenes } from './sceneTypes';

export type ExportFormat = 'pdf' | 'png' | 'text';

// 넣을 내용 (피그마 '리포트 내보내기 창')
export interface ExportContents {
  report: boolean; // 발표 리포트
  qa: boolean; // 질의응답 리포트 (끝난 연습이 있을 때)
  compare: boolean; // 회차 비교 (분석이 끝난 회차 2개부터)
  scenes: boolean; // 발표 영상의 문제 구간 장면
}

// 내보낼 질의응답 연습 하나 — 질의응답 탭에서 보고 있는 연습(지난 연습 포함), 다른 탭에서는 마지막 연습
export interface QaExport {
  report: QaReport;
  // 연습이 끝난 시각. 지난 연습 목록의 한국 시각('2026-12-02T16:21:03')이나 리포트의 UTC 시각('…Z') — 모르면 null
  practicedAt: string | null;
}

// 발표 회차가 있어야 넣을 수 있는 것 (발표 리포트 · 문제 구간 장면 · 회차 비교)
export function needsAttempt(contents: ExportContents): boolean {
  return contents.report || contents.scenes || contents.compare;
}

// 시간대가 붙은 시각 ('…Z', '…+09:00')
const OFFSET_AT_END = /(Z|[+-]\d{2}:?\d{2})$/i;
const NAIVE_TIME = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})/;
const SEOUL_PARTS = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Seoul',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

// 연습이 끝난 시각 → 한국 시각 'YYYY-MM-DDTHH:mm'. 읽지 못하면 null
// 브라우저 시간대와 상관없이 같은 연습은 같은 날짜·파일 이름이 나오게 (#287 리뷰)
// - 시간대가 붙은 값(리포트의 UTC '…Z')은 한국 시각으로 바꿈
// - 시간대가 없는 값(지난 연습 목록 — 서버가 한국 시각으로 줌)은 그대로 씀 (브라우저 시간대로 읽으면 하루가 밀릴 수 있어서)
export function localPracticedAt(practicedAt: string | null): string | null {
  if (practicedAt === null) return null;
  if (!OFFSET_AT_END.test(practicedAt)) {
    return NAIVE_TIME.exec(practicedAt)?.[1] ?? null;
  }
  const date = new Date(practicedAt);
  if (Number.isNaN(date.getTime())) return null;
  const part = Object.fromEntries(
    SEOUL_PARTS.formatToParts(date).map(({ type, value }) => [type, value]),
  );
  return `${part.year}-${part.month}-${part.day}T${part.hour}:${part.minute}`;
}

// '12.02 16:21 연습' — 시각을 모르면 'N번째 연습'
export function qaPracticeLabel(qa: QaExport): string {
  const when = localPracticedAt(qa.practicedAt);
  return when === null
    ? `${qa.report.practice}번째 연습`
    : `${formatMonthDay(when)} ${formatTime(when)} 연습`;
}

// 파일 이름 (PDF는 브라우저가 .pdf를 붙이고, 그림은 .png를 붙임)
// - 발표 리포트를 넣으면 '발표 리포트_…', 회차 비교·장면만이면 '리포트_…' (회차 비교만 내보낸 파일이 '발표 리포트'로 보이지 않게)
// - 질의응답 리포트만이면 '질의응답 리포트_제안 이름_1202' (발표 회차가 없을 수도 있어서 제안 이름으로)
export function exportFileName(
  report: ReportView | null,
  contents: ExportContents,
  qa: QaExport | null,
  proposalTitle: string,
): string {
  if (report !== null && needsAttempt(contents)) {
    const base = printTitle(report.header);
    return contents.report ? base : base.replace(/^발표 리포트/, '리포트');
  }
  const when = qa === null ? null : localPracticedAt(qa.practicedAt);
  const day = when === null ? '' : formatMonthDay(when).replace('.', '');
  return ['질의응답 리포트', fileSafeTitle(proposalTitle), day]
    .filter((part) => part !== '')
    .join('_');
}

// 문제 구간 한 줄 — '06:58 · 7장 · 말이 빨라요 — 문장 끝마다 반 박자 쉬어 보세요'
export function sceneLine(problem: ReportAlert): string {
  const time = problem.startSec === null ? '–' : formatClock(Math.floor(problem.startSec));
  const slide = problem.slide === null ? null : `${problem.slide}장`;
  const text = problem.text ?? '구간 피드백';
  const head = [time, slide, text].filter((part) => part !== null).join(' · ');
  return problem.tip === null ? head : `${head} — ${problem.tip}`;
}

// 장면으로 넣을 문제 구간: 시각을 아는 구간만 (그 시각의 영상 장면을 잘라 넣음)
export function sceneProblems(report: ReportView): ReportAlert[] {
  return pickProblems(report.alerts).filter((problem) => problem.startSec !== null);
}

// ── 질의응답 리포트 (평가위원별 요약 · 전체 수 · 질문별 판정·피드백) ──

// '전체 질문 5개 · 맞음 2 · 부분 맞음 1 · 틀림 1 · 모름 1 · 평균 답변 0:21'
export function qaSummaryLine(report: QaReport): string {
  const avg = formatAnswerTime(report.summary.avgSeconds);
  return [
    `전체 질문 ${totalQuestions(report.summary)}개`,
    ...verdictCounts(report.summary).map(({ verdict, count }) => `${verdict} ${count}`),
    ...(avg === null ? [] : [`평균 답변 ${avg}`]),
  ].join(' · ');
}

// 질문 한 줄의 머리 — '질문' · '꼬리질문' · '끼어들기' + 판정 + 답한 시간. 예 '꼬리질문 · 부분 맞음 · 0:21'
export function qaItemHead(item: QaAnswerItem): string {
  const time = formatAnswerTime(item.seconds);
  return [kindLabel(item.kind), item.verdict ?? '판정 없음', ...(time === null ? [] : [time])].join(
    ' · ',
  );
}

// 비어 있지 않은 글만 (서버가 빈 글로 주는 칸이 있어서)
export function filled(text: string | null | undefined): string | null {
  const trimmed = (text ?? '').trim();
  return trimmed === '' ? null : trimmed;
}

function qaText(qa: QaExport): string {
  const { report } = qa;
  const lines = [`■ 질의응답 리포트 (${qaPracticeLabel(qa)})`, qaSummaryLine(report)];

  if (report.evaluators.length > 0) {
    lines.push('', '평가위원별');
    report.evaluators.forEach((card) => {
      lines.push(`- ${card.name}: ${card.verdict} (${evaluatorCountsText(card)})`);
      card.good.forEach((text) => lines.push(`  잘한 점: ${text}`));
      card.improve.forEach((text) => lines.push(`  아쉬운 점: ${text}`));
    });
  }

  if (report.sets.length > 0) {
    lines.push('', '질문별 판정');
    report.sets.forEach((set, index) => {
      lines.push(`${index + 1}. ${evaluatorName(report, set.evaluator)} · ${set.status}`);
      set.items.forEach((item) => {
        lines.push(`  [${qaItemHead(item)}] ${item.question}`);
        // PDF·그림과 같은 순서: 내 답 → 잘한 점 → 아쉬운 점 → 예시 답 (#287 리뷰)
        const answer = filled(item.answer);
        const good = filled(item.good);
        const improve = filled(item.improve);
        const better = filled(item.betterAnswer);
        if (answer !== null) lines.push(`    내 답: ${answer}`);
        if (good !== null) lines.push(`    잘한 점: ${good}`);
        if (improve !== null) lines.push(`    아쉬운 점: ${improve}`);
        if (better !== null) lines.push(`    예시 답: ${better}`);
      });
    });
  }

  if (report.unanswered.length > 0) {
    lines.push('', `답하지 못한 질문 ${report.unanswered.length}개`);
    report.unanswered.forEach((item) =>
      lines.push(`- ${item.question} (${kindLabel(item.kind)} · ${item.reason})`),
    );
  }
  return lines.join('\n');
}

// 고칠 것 한 칸 → 줄들 (화면 CoachingCards의 칸과 같은 순서: 분류 · 시각 — 행동 제목 / 한 문장 / 고른 목표 결과 / 엔진이 본 것 · 확실도)
function cardLines(card: CoachingCard, index: number): string[] {
  const time = card.t0 === null ? null : formatClock(Math.round(card.t0));
  const head = [card.category, time].filter((part) => part !== null).join(' · ');
  const lines = [`${index + 1}. ${head} — ${card.headline}`, `   ${card.description}`];
  if (card.planNote !== null) lines.push(`   ${card.planNote}`);
  // 요약 규칙 칸(옛 리포트)은 설명이 곧 근거라 따로 없음 — 화면과 같게
  const evidence =
    card.source === 'summary'
      ? ''
      : [card.what, card.confidence].filter((part) => part !== null && part !== '').join(' · ');
  if (evidence !== '') lines.push(`   ${evidence}`);
  return lines;
}

// 리포트 '종합 평가' — 화면 첫 화면의 고칠 것(최대 3칸)과 펼친 상세의 유형별 확인 항목 (W-B7, 작업 명세 F3)
// 유형은 지금 제안의 유형이 아니라 그 회차를 분석할 때 쓴 기준(report.context) — 화면 상세와 같게
export function overallText(report: ReportWithScenes): string {
  const screen = coachingCards(report);
  const lines = ['이번 회차에서 고칠 것'];
  if (screen.cards.length === 0) lines.push('이번 회차에서 짚을 장면을 찾지 못했어요.');
  screen.cards.forEach((card, index) => lines.push(...cardLines(card, index)));
  screen.holds.forEach((hold) => lines.push(`[측정 보류] ${hold}`));

  const rows = checkRows(report);
  lines.push('', `${contextLabel(report.context)} 확인 항목`);
  if (rows.length === 0) lines.push('이 회차에는 유형별 확인 항목이 없어요.');
  rows.forEach((row) => {
    lines.push(`- [${row.status}] ${row.label}`);
    if (row.quote !== null) lines.push(`  “${row.quote}”`);
    if (row.reason !== null) lines.push(`  ${row.reason}`);
    if (row.wait !== null) lines.push(`  ${row.wait}`);
    if (row.note !== null) lines.push(`  ${row.note}`);
  });
  return lines.join('\n');
}

// "글자만 복사" — 메일 본문에 붙일 수 있게 제목 줄과 빈 줄로 묶음
// report는 발표 리포트·장면·회차 비교를 넣을 때만 씀 (질의응답만이면 null이어도 됨)
export function exportText(
  report: ReportView | null,
  contents: ExportContents,
  compare: CompareView | null,
  qa: QaExport | null,
  proposalTitle: string,
): string {
  const blocks: string[] = [];
  const withAttempt = report !== null && needsAttempt(contents);
  if (withAttempt) {
    const { header } = report;
    const date = header.rehearsedAt === null ? '' : ` · ${header.rehearsedAt.slice(0, 10)} 연습`;
    blocks.push(`[${header.proposalTitle}] ${header.attemptNo}회차 리포트${date}`);
  } else {
    blocks.push(`[${proposalTitle}] 질의응답 리포트`);
  }

  if (withAttempt && contents.report) {
    const { score, items, header } = report;
    const lines = ['■ 발표 리포트', overallText(report), ''];
    const scoreLabel = reportScoreLabel(items, header.rubricVersion);
    if (usesFiveItemTotal(header.rubricVersion)) {
      const result = score.total100 === null ? '보류' : `${score.total100} / 100`;
      lines.push(`이번 ${scoreLabel}: ${result} (${fiveItemBasisText(score)})`);
      if (score.total100 === null && header.scoreHoldMessage) lines.push(header.scoreHoldMessage);
    } else {
      lines.push(
        score.total100 === null
          ? `이번 ${scoreLabel}: 측정 못 함`
          : `이번 ${scoreLabel}: ${score.total100} / 100 (측정한 ${score.basisUsed}개 항목 평균)`,
      );
    }
    if (header.durationSec !== null) {
      const limit =
        header.presentationMinutes === null ? '' : ` (제한 ${header.presentationMinutes}분)`;
      lines.push(`발표 시간: ${formatClock(Math.round(header.durationSec))}${limit}`);
    }
    const scored = items.filter((item) => item.label !== null);
    if (scored.length > 0) {
      lines.push(
        `항목별 점수: ${scored
          .map((item) => `${item.label} ${item.score100 === null ? '–' : item.score100}`)
          .join(' · ')}`,
      );
    }
    const focus = pickNextFocus(report);
    lines.push(`다음 연습: ${focus.title}`);
    focus.chips.forEach((chip) => lines.push(`- ${chip}`));
    blocks.push(lines.join('\n'));
  }

  if (contents.qa && qa !== null) blocks.push(qaText(qa));

  if (withAttempt && contents.scenes) {
    const problems = pickProblems(report.alerts);
    blocks.push(
      [
        `■ 문제 구간 ${problems.length}곳`,
        ...(problems.length === 0 ? ['짚을 구간이 없어요.'] : problems.map(sceneLine)),
      ].join('\n'),
    );
  }

  if (contents.compare && compare !== null && compare.attempts.length > 0) {
    blocks.push(['■ 회차 비교', toMetricText(compare.attempts, compare.metrics)].join('\n'));
  }

  return blocks.join('\n\n');
}
