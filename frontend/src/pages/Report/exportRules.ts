// pages/Report/exportRules.ts — 리포트 내보내기 창에서 "무엇을 넣고, 글자로는 어떻게 쓸지" (화면 없이 계산만)
import type { CompareView, ReportAlert, ReportView } from '@/types/api';
import { formatClock } from '@/utils/duration';
import { toMetricText } from '@/pages/Compare/metricText';
import { pickNextFocus, pickProblems, printTitle } from './reportRules';

export type ExportFormat = 'pdf' | 'png' | 'text';

// 넣을 내용 (피그마 '리포트 내보내기 창')
export interface ExportContents {
  report: boolean; // 발표 리포트
  compare: boolean; // 회차 비교 (분석이 끝난 회차 2개부터)
  scenes: boolean; // 발표 영상의 문제 구간 장면
}

// 파일 이름 (PDF는 브라우저가 .pdf를 붙이고, 그림은 .png를 붙임)
// 발표 리포트를 안 넣으면 '리포트_…'로 — 회차 비교만 내보낸 파일이 '발표 리포트'로 보이지 않게
export function exportFileName(report: ReportView, contents: ExportContents): string {
  const base = printTitle(report.header);
  return contents.report ? base : base.replace(/^발표 리포트/, '리포트');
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

// "글자만 복사" — 메일 본문에 붙일 수 있게 제목 줄과 빈 줄로 묶음
export function exportText(
  report: ReportView,
  contents: ExportContents,
  compare: CompareView | null,
): string {
  const { header, score, items } = report;
  const blocks: string[] = [];
  const date = header.rehearsedAt === null ? '' : ` · ${header.rehearsedAt.slice(0, 10)} 연습`;
  blocks.push(`[${header.proposalTitle}] ${header.attemptNo}회차 리포트${date}`);

  if (contents.report) {
    const lines = ['■ 발표 리포트'];
    lines.push(
      score.total100 === null
        ? '이번 발표 점수: 측정 못 함'
        : `이번 발표 점수: ${score.total100} / 100 (측정한 ${score.basisUsed}개 항목 평균)`,
    );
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

  if (contents.scenes) {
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
