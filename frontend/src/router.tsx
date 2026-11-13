// src/router.tsx — 라우트 정의 (주소 → 화면 연결). 주소를 만드는 함수는 src/paths.ts
import { createBrowserRouter, Navigate } from 'react-router';
import { MainLayout } from '@/layouts/MainLayout';
import { ProposalLayout } from '@/layouts/ProposalLayout';
import { ComparePage } from '@/pages/Compare/ComparePage';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { OverviewPage } from '@/pages/Overview/OverviewPage';
import { RehearsalLayout } from '@/pages/Rehearsal/RehearsalLayout';
import { paths } from '@/paths';
import { PlaceholderPage } from '@/pages/Placeholder/PlaceholderPage';
import { ProposalsPage } from '@/pages/Proposals/ProposalsPage';

export const router = createBrowserRouter([
  // 제안 밖 화면 — 헤더에 로고와 프로필만
  {
    element: <MainLayout />,
    children: [
      { path: '/', element: <Navigate to={paths.proposals()} replace /> },
      // 아래 PlaceholderPage는 각 담당자가 자기 화면으로 바꿈
      { path: '/proposals', element: <ProposalsPage /> }, // 승민
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  // 제안 안 화면 — 헤더에 단계 탭이 붙음
  {
    path: '/proposals/:proposalId',
    element: <ProposalLayout />,
    children: [
      { index: true, element: <OverviewPage /> }, // 인서
      // '제안 발표 준비' 단계 — 하위 탭(발표 리포트·회차 비교)을 같이 씀
      {
        element: <RehearsalLayout />,
        children: [
          { path: 'attempts/:attemptId/report', element: <PlaceholderPage name="발표 리포트" /> }, // 승민
          { path: 'compare', element: <ComparePage /> }, // 인서
        ],
      },
    ],
  },
]);
