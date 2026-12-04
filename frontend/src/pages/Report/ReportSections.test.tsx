// 리포트 본문 전체(ReportSections)의 차례 — 고칠 것 → 영상 다시 보기 → 점수 영역 → 접힌 상세 → 다음 연습
// 점수 영역(이번 발표 점수 · 회차별 종합 점수)은 첫 화면, 영상 다시 보기 아래 (12/3 인서 님 결정, #327 지원 님 요청 시험)
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, it } from 'vitest';
import { MOCK_REPORT } from '@/mocks/attempts';
import { withMockScenes } from '@/mocks/reportScenes';
import { ReportSections } from './ReportPage';
import type { ReportWithScenes } from './sceneTypes';

function render(defaultOpen: boolean, report = withMockScenes<ReportWithScenes>(MOCK_REPORT, 3)) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <ReportSections
          proposalId={1}
          report={report}
          videoSource={null}
          // 화면(영상 칸 있음)은 상세가 접혀 있고, 내보내기(video=null)는 펼친 채
          video={
            defaultOpen
              ? null
              : {
                  ref: { current: null },
                  failed: false,
                  onFailedChange: () => undefined,
                  onSeek: () => undefined,
                }
          }
          onPractice={() => undefined}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

it('화면: 고칠 것 → 영상 다시 보기 → 점수 영역(첫 화면) → 접힌 상세', () => {
  const html = render(false);
  const order = [
    '이번 회차에서 고칠 것',
    '발표 영상 다시 보기',
    '이번 발표 점수',
    '설득형 기준 · 핵심 결과',
    '자세히 보기',
  ].map((text) => html.indexOf(text));
  expect(order.every((index) => index >= 0)).toBe(true);
  expect([...order].sort((a, b) => a - b)).toEqual(order);
  // 점수 영역은 접힌 상세 안(hidden)이 아니라 바깥
  const hiddenPanel = html.indexOf('hidden=""', html.indexOf('자세히 보기'));
  expect(html.indexOf('이번 발표 점수')).toBeLessThan(hiddenPanel);
});

it('기준표 1.4 화면과 내보내기 모두 다섯 항목 비중과 결측을 표시한다', () => {
  const report = withMockScenes<ReportWithScenes>(MOCK_REPORT, 3);
  report.header = { ...report.header, rubricVersion: '1.4+engagement+msg' };
  report.score = { ...report.score, basisUsed: 5, basisOf: 5, total100: 88 };
  report.items = report.items.map((item) => ({ ...item, inTotal: true, score100: 88 }));
  for (const print of [false, true]) {
    const html = render(print, report);
    expect(html).toContain('이번 발표 종합점수');
    expect(html).toContain('5/5개 측정 · 각 항목 20%');
  }
  report.score = { ...report.score, basisUsed: 4, total100: null };
  report.items = report.items.map((item) => item.key === 'structure' ? { ...item, score100: null } : item);
  const held = render(false, report);
  expect(held).toContain('4/5개 측정 · 종합점수 보류');
  expect(held).not.toContain('총점에서 빼요');
});
