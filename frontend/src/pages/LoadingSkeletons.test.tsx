// 화면마다 받는 동안 도는 표시 대신 회색 자리가 나오는지 (12/3 인서 님: 모든 화면이 로딩될 때 회색으로)
// 캐시가 비어 있으면 쿼리는 받는 중(isPending) — renderToStaticMarkup은 효과를 돌리지 않아 실제로 받으러 가지 않음
import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import { ComparePage } from './Compare/ComparePage';
import { RequireDocuments } from './Documents/RequireDocuments';
import { ProposalHomePage } from './ProposalHome/ProposalHomePage';
import { ProposalsPage } from './Proposals/ProposalsPage';
import { QaReportPage } from './Report/QaReportPage';
import { RehearsalSkeleton } from './Rehearsal/components/RehearsalSkeleton';
import { ScriptPage, ScriptPageSkeleton } from './Script/ScriptPage';

const SPINNER_TEXT = '불러오고 있어요'; // components/Loading의 기본 글

function render(path: string, pattern: string, element: ReactNode) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={pattern} element={element} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('받는 동안 회색 자리', () => {
  it('발표 스크립트 — 필수 자료를 확인하는 동안에도 스크립트 화면의 회색 자리 (도는 표시 아님)', () => {
    const html = render(
      '/proposals/7/script',
      '/proposals/:proposalId/script',
      <RequireDocuments need="script" loading={(id) => <ScriptPageSkeleton proposalId={id} />}>
        <ScriptPage />
      </RequireDocuments>,
    );
    expect(html).toContain('발표 스크립트를 불러오는 중이에요');
    expect(html).toContain('발표 스크립트');
    expect(html).not.toContain(SPINNER_TEXT);
  });

  it('발표 리허설 — 필수 자료를 확인하는 동안 리허설 회색 자리', () => {
    const html = render(
      '/proposals/7/rehearsal',
      '/proposals/:proposalId/rehearsal',
      <RequireDocuments need="rehearsal" loading={(id) => <RehearsalSkeleton proposalId={id} />}>
        <p>장치 확인</p>
      </RequireDocuments>,
    );
    expect(html).toContain('발표 리허설을 준비하는 중이에요');
    expect(html).not.toContain('장치 확인');
    expect(html).not.toContain(SPINNER_TEXT);
  });

  it('내 제안 목록', () => {
    const html = render('/proposals', '/proposals', <ProposalsPage />);
    expect(html).toContain('내 제안을 불러오는 중이에요');
    expect(html).not.toContain(SPINNER_TEXT);
  });

  it('제안 홈', () => {
    const html = render('/proposals/7', '/proposals/:proposalId', <ProposalHomePage />);
    expect(html).toContain('제안 홈을 불러오는 중이에요');
    expect(html).not.toContain(SPINNER_TEXT);
  });

  it('질의응답 리포트 — 마지막 연습·고른 지난 연습 둘 다 이름 있는 상태 요소로 알림 (#349 지원 님)', () => {
    for (const path of ['/proposals/7/qa-report', '/proposals/7/qa-report?report=3']) {
      const html = render(path, '/proposals/:proposalId/qa-report', <QaReportPage />);
      expect(html).toMatch(/role="status" aria-label="질의응답 리포트를 불러오는 중이에요"/);
      expect(html).not.toContain(SPINNER_TEXT);
    }
  });

  it('회차 비교', () => {
    const html = render('/proposals/7/compare', '/proposals/:proposalId/compare', <ComparePage />);
    expect(html).toContain('회차 비교를 불러오는 중이에요');
    expect(html).not.toContain(SPINNER_TEXT);
  });
});
