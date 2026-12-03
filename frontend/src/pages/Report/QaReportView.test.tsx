import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, it } from 'vitest';
import { mockGetQaReport } from '@/mocks/qaReport';
import { QaReportView } from './components/QaReportView';

it('지정 연습의 미답변도 보여 주되 질문 선택은 최신 리포트에서만 연다', async () => {
  // 독립적인 가상 제안. 두 번의 채점 중 응답 뒤 예시 리포트를 받는다.
  const responses = await Promise.all([1, 2, 3].map(() => mockGetQaReport(101)));
  const report = responses[2].report;
  if (!report) throw new Error('예시 리포트 없음');
  const render = (readOnly: boolean) =>
    renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <QaReportView proposalId={101} report={report} readOnly={readOnly} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
  const pinned = render(true);
  expect(pinned).toContain(report.unanswered[0].question);
  expect(pinned).toMatch(/<button[^>]*disabled[^>]*>다음 회차에 넣기/);
  expect(pinned).toMatch(
    /href="\/proposals\/101\/qa-report"[^>]*>최신 리포트에서 다음 연습 질문 고르기/,
  );
  const latest = render(false);
  expect(latest).not.toMatch(/<button[^>]*disabled[^>]*>다음 회차에 넣기/);
  expect(latest).not.toContain('최신 리포트에서 다음 연습 질문 고르기');
});
