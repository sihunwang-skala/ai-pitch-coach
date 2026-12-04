// 리포트 틀의 탭 — 질의응답을 안 했으면 질의응답 리포트 탭도 발표 리포트 탭처럼 끔 (12/4 인서 님)
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router';
import { expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import { RehearsalLayout } from './RehearsalLayout';

function render(qaPracticed: boolean) {
  const client = new QueryClient();
  client.setQueryData(queryKeys.attempts(17), []);
  client.setQueryData(queryKeys.proposalHome(17), { qaPracticed });
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/proposals/17/compare']}>
        <Routes>
          <Route path="/proposals/:proposalId/compare" element={<RehearsalLayout />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function tab(html: string, label: string): string {
  return html.match(new RegExp(`<button[^>]*role="tab"[^>]*>${label}</button>`))?.[0] ?? '';
}

it('질의응답을 아직 안 했으면 질의응답 리포트 탭을 끄고, 마우스를 올리면 이유를 보여 준다', () => {
  const qaTab = tab(render(false), '질의응답 리포트');
  expect(qaTab).toContain('disabled=""');
  expect(qaTab).toContain('title="질의응답 리포트는 질의응답을 연습한 뒤부터 볼 수 있어요"');
});

it('질의응답을 했으면 질의응답 리포트 탭을 연다', () => {
  const qaTab = tab(render(true), '질의응답 리포트');
  expect(qaTab).not.toBe('');
  expect(qaTab).not.toContain('disabled');
});

it('회차 비교를 못 여는 이유는 탭 줄에 따로 적지 않는다 (빈 화면 안내 줄에 같이 적음)', () => {
  expect(render(false)).not.toContain('>회차 비교는 발표를 2번 분석한 뒤부터 볼 수 있어요<');
});
