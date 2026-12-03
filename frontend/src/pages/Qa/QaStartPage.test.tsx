import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router';
import { expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import { QaStartPage } from './QaStartPage';

it('최초 질문 조회가 실패하면 편집 입력을 비활성화하고 재시도를 제공한다', async () => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryOnMount: false } },
  });
  const proposalId = 17;
  client.setQueryData(queryKeys.proposal(proposalId), { id: proposalId, title: '질문 시험' });
  client.setQueryData(queryKeys.attempts(proposalId), [{ status: 'DONE' }]);
  client.setQueryData(queryKeys.documents(proposalId), []);
  await expect(
    client.fetchQuery({
      queryKey: queryKeys.myQuestions(proposalId),
      queryFn: () => Promise.reject(new Error('질문 조회 실패')),
    }),
  ).rejects.toThrow('질문 조회 실패');

  const html = renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/proposals/17/qa']}>
        <Routes>
          <Route path="/proposals/:proposalId/qa" element={<QaStartPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(html).toContain('다시 불러오기');
  expect(html).toMatch(/<input(?=[^>]*aria-label="추가할 질문")(?=[^>]*disabled)[^>]*>/);
});
