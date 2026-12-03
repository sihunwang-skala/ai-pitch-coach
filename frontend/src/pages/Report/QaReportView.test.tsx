import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import { mockGetQaReport } from '@/mocks/qaReport';
import { useQaReportQuery } from '@/queries/qaReport';
import { QaReportView } from './components/QaReportView';

it('홈의 최신 리포트가 READY여도 종료 링크에서는 해당 연습의 GRADING을 본다', () => {
  const client = new QueryClient();
  const target = { talkId: 'attempt-25', practice: 2 };
  client.setQueryData(queryKeys.qaReport(21), { status: 'READY' });
  client.setQueryData(queryKeys.qaPracticeReport(21, target.talkId, target.practice), {
    status: 'GRADING',
  });
  function ReportStatuses() {
    const latest = useQaReportQuery(21, { staleTime: 60_000 });
    const pinned = useQaReportQuery(21, { target });
    return <span>{`${latest.data?.status} / ${pinned.data?.status}`}</span>;
  }
  const statuses = renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <ReportStatuses />
    </QueryClientProvider>,
  );
  expect(statuses).toContain('READY / GRADING');
});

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
  expect(pinned).toMatch(/<input type="checkbox"[^>]*disabled/);
  const latest = render(false);
  // 처음에는 아무것도 안 골라서(모두 +) 넣기 버튼은 꺼져 있지만, 체크 칸은 눌러서 고를 수 있음 (12/3 피드백)
  expect(latest).toMatch(/<button[^>]*disabled[^>]*>다음 회차에 넣기 \(0\)/);
  expect(latest).not.toMatch(/<input type="checkbox"[^>]*disabled/);
  expect(latest).not.toMatch(/<input type="checkbox"[^>]*checked/);
  expect(latest).not.toContain('✓');
  expect(latest).not.toContain('최신 리포트에서 다음 연습 질문 고르기');
});
