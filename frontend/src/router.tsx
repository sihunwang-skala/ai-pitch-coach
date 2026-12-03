// src/router.tsx — 라우트 정의 (주소 → 화면 연결). 주소를 만드는 함수는 src/paths.ts
// 화면 구성과 순서는 피그마 기준. 줄 끝 이름은 그 화면 담당자
import { createBrowserRouter } from 'react-router';
import { MainLayout } from '@/layouts/MainLayout';
import { ProposalLayout } from '@/layouts/ProposalLayout';
import { PublicLayout } from '@/layouts/PublicLayout';
import { RequireAuth } from '@/layouts/RequireAuth';
import { RootPage } from '@/layouts/RootPage';
import { AccountSettingsPage } from '@/pages/Settings/AccountSettingsPage';
import { AuthCallbackPage } from '@/pages/AuthCallback/AuthCallbackPage';
import { NotificationSettingsPage } from '@/pages/Settings/NotificationSettingsPage';
import { ComparePage } from '@/pages/Compare/ComparePage';
import { DeviceCheckPage } from '@/pages/DeviceCheck/DeviceCheckPage';
import { DocumentsPage } from '@/pages/Documents/DocumentsPage';
import { RequireDocuments } from '@/pages/Documents/RequireDocuments';
import { RehearsalSkeleton } from '@/pages/Rehearsal/components/RehearsalSkeleton';
import { LoginPage } from '@/pages/Login/LoginPage';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { PricingPage } from '@/pages/Pricing/PricingPage';
import { ProposalHomePage } from '@/pages/ProposalHome/ProposalHomePage';
import { ProposalsPage } from '@/pages/Proposals/ProposalsPage';
import { QaPage } from '@/pages/Qa/QaPage';
import { QaStartPage } from '@/pages/Qa/QaStartPage';
import { QaReportPage } from '@/pages/Report/QaReportPage';
import { ReportPage } from '@/pages/Report/ReportPage';
import { RehearsalLayout } from '@/pages/Rehearsal/RehearsalLayout';
import { RehearsalLivePage } from '@/pages/Rehearsal/RehearsalLivePage';
import { RehearsalUploadPage } from '@/pages/Rehearsal/RehearsalUploadPage';
import { ScriptPage, ScriptPageSkeleton } from '@/pages/Script/ScriptPage';
import { SignupPage } from '@/pages/Signup/SignupPage';

export const router = createBrowserRouter([
  // 로그인 전 화면 — 헤더에 로고와 로그인 링크만
  {
    element: <PublicLayout />,
    children: [
      { path: '/', element: <RootPage /> }, // 승민 (랜딩)
      { path: '/login', element: <LoginPage /> }, // 인서
      { path: '/signup', element: <SignupPage /> }, // 인서 — 이메일 가입 + 간편 가입(구글). VITE_SIGNUP_ENABLED가 꺼져 있으면 로그인으로
      { path: '/auth/callback', element: <AuthCallbackPage /> }, // 인서 — 간편 로그인에서 돌아오는 곳
      { path: '/pricing', element: <PricingPage /> }, // 승민 (화면만, 결제 없음)
    ],
  },
  // 여기부터는 로그인해야 볼 수 있음
  {
    element: <RequireAuth />,
    children: [
      // 제안 밖 화면 — 헤더에 로고와 프로필만
      {
        element: <MainLayout />,
        children: [
          { path: '/proposals', element: <ProposalsPage /> }, // 승민
          { path: '/settings/account', element: <AccountSettingsPage /> }, // 인서 — 계정 설정 (QA 피드백 16번)
          { path: '/settings/notifications', element: <NotificationSettingsPage /> }, // 인서 — 알림 설정
          { path: '*', element: <NotFoundPage /> },
        ],
      },
      // 제안 안 화면 — 헤더 가운데에 메뉴가 붙음 (홈 · 자료 올리기 · … · 리포트)
      {
        path: '/proposals/:proposalId',
        element: <ProposalLayout />,
        children: [
          { index: true, element: <ProposalHomePage /> }, // 승민 — 제안 홈 (준비 단계 ①~④)
          { path: 'documents', element: <DocumentsPage /> }, // 인서 — 자료 올리기
          {
            path: 'script',
            element: (
              <RequireDocuments
                need="script"
                loading={(id) => <ScriptPageSkeleton proposalId={id} />}
              >
                <ScriptPage />
              </RequireDocuments>
            ),
          }, // 인서 — 발표 스크립트 (제안서·발표 자료가 있어야 함)
          {
            path: 'rehearsal',
            element: (
              <RequireDocuments
                need="rehearsal"
                loading={(id) => <RehearsalSkeleton proposalId={id} />}
              >
                <DeviceCheckPage />
              </RequireDocuments>
            ),
          }, // 인서 — 시작 전 장치 확인 (리허설 셋은 제안서가 있어야 함)
          {
            path: 'rehearsal/live',
            element: (
              <RequireDocuments
                need="rehearsal"
                loading={(id) => <RehearsalSkeleton proposalId={id} />}
              >
                <RehearsalLivePage />
              </RequireDocuments>
            ),
          }, // 인서 — 실시간 발표(녹화)
          {
            path: 'rehearsal/upload',
            element: (
              <RequireDocuments
                need="rehearsal"
                loading={(id) => <RehearsalSkeleton proposalId={id} />}
              >
                <RehearsalUploadPage />
              </RequireDocuments>
            ),
          }, // 인서 — 영상 올리기
          { path: 'qa', element: <QaStartPage /> }, // 인서 — 질의응답 연습 · 시작 전 (진행 방법 + 내 질문)
          { path: 'qa/practice', element: <QaPage /> }, // 인서 — 질의응답 연습 (실시간 음성)
          // '리포트' 메뉴 — 탭(발표 리포트 · 질의응답 리포트 · 회차 비교)을 같이 씀
          {
            element: <RehearsalLayout />,
            children: [
              {
                path: 'attempts/:attemptId/report',
                element: <ReportPage />, // 승민
              },
              { path: 'qa-report', element: <QaReportPage /> }, // 승민 (질의응답 리포트, 백엔드 #193)
              { path: 'compare', element: <ComparePage /> }, // 인서
            ],
          },
        ],
      },
    ],
  },
]);
