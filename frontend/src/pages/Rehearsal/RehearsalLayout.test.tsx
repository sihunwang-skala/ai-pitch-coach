// 리포트 틀의 탭 — 질의응답을 안 했으면 질의응답 리포트 탭도 발표 리포트 탭처럼 끔 (12/4 인서 님)
// 첫 연습을 마치고 리포트를 안 열어 아직 저장 전(qaPracticed false)이어도 Q&A 서버에 연습이 있으면 켬 (#421 지원 님)
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router';
import { expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import type { QaReportStatus } from '@/types/api';
import { RehearsalLayout } from './RehearsalLayout';

// qaStatus: Q&A 서버에서 받아 둔 마지막 연습의 상태. undefined면 아직 못 받음(받는 중·실패)
// failedAgain: 받아 둔 값은 그대로 두고, 그 뒤 다시 받기가 실패한 상태로 (예: Q&A 서버 503)
function render(qaPracticed: boolean, qaStatus?: QaReportStatus, failedAgain = false) {
  // 화면을 그릴 때 다시 받지 않게 (받아 둔 값으로만 판단)
  const client = new QueryClient({ defaultOptions: { queries: { refetchOnMount: false } } });
  client.setQueryData(queryKeys.attempts(17), []);
  client.setQueryData(queryKeys.proposalHome(17), { qaPracticed });
  if (qaStatus !== undefined) {
    client.setQueryData(queryKeys.qaReport(17), { status: qaStatus, report: null });
  }
  if (failedAgain) {
    // TanStack Query는 다시 받기가 실패해도 전에 받은 data를 남겨 둠 → data NONE + 오류
    client
      .getQueryCache()
      .find({ queryKey: queryKeys.qaReport(17), exact: true })
      ?.setState({ status: 'error', error: new Error('503'), fetchStatus: 'idle' });
  }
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
  const qaTab = tab(render(false, 'NONE'), '질의응답 리포트');
  expect(qaTab).toContain('disabled=""');
  expect(qaTab).toContain('title="질의응답 리포트는 질의응답을 연습한 뒤부터 볼 수 있어요"');
});

it('질의응답을 했으면 질의응답 리포트 탭을 연다', () => {
  const qaTab = tab(render(true), '질의응답 리포트');
  expect(qaTab).not.toBe('');
  expect(qaTab).not.toContain('disabled');
});

it.each<QaReportStatus>(['READY', 'GRADING', 'FAILED'])(
  '첫 연습을 마치고 리포트를 안 열어 아직 저장 전이어도(%s) 질의응답 리포트 탭을 연다',
  (status) => {
    const qaTab = tab(render(false, status), '질의응답 리포트');
    expect(qaTab).not.toBe('');
    expect(qaTab).not.toContain('disabled');
  },
);

it('Q&A 서버에서 아직 못 받았으면(받는 중·실패) 막지 않는다', () => {
  expect(tab(render(false), '질의응답 리포트')).not.toContain('disabled');
});

it('전에 받아 둔 NONE이 있어도 다시 받기가 실패하면 막지 않는다', () => {
  expect(tab(render(false, 'NONE', true), '질의응답 리포트')).not.toContain('disabled');
});

it('회차 비교를 못 여는 이유는 탭 줄에 따로 적지 않는다 (빈 화면 안내 줄에 같이 적음)', () => {
  expect(render(false, 'NONE')).not.toContain(
    '>회차 비교는 발표를 2번 분석한 뒤부터 볼 수 있어요<',
  );
});
