// 리포트 본문 전체(ReportSections)의 차례 — 이번 발표 점수 · 고칠 것 → 영상 다시 보기 → 접힌 상세 → 다음 연습
// 이번 발표 점수는 '이번 회차에서 고칠 것' 카드 맨 왼쪽, 회차별 종합 점수는 없음 (12/4 QA 24번 인서 님)
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, it } from 'vitest';
import { MOCK_REPORT } from '@/mocks/attempts';
import { withMockScenes } from '@/mocks/reportScenes';
import { ReportSections } from './ReportPage';
import type { ReportWithScenes } from './sceneTypes';

function render(defaultOpen: boolean) {
  const report = withMockScenes<ReportWithScenes>(MOCK_REPORT, 3);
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

it('화면: 고칠 것(맨 왼쪽 이번 발표 점수) → 영상 다시 보기 → 접힌 상세', () => {
  const html = render(false);
  const order = [
    '이번 회차에서 고칠 것',
    '이번 발표 점수',
    '발표 영상 다시 보기',
    '설득형 기준 · 핵심 결과',
    '자세히 보기',
  ].map((text) => html.indexOf(text));
  expect(order.every((index) => index >= 0)).toBe(true);
  expect([...order].sort((a, b) => a - b)).toEqual(order);
  // 점수 영역은 접힌 상세 안(hidden)이 아니라 바깥
  const hiddenPanel = html.indexOf('hidden=""', html.indexOf('자세히 보기'));
  expect(html.indexOf('이번 발표 점수')).toBeLessThan(hiddenPanel);
  expect(html).not.toContain('회차별 종합 점수');
});
