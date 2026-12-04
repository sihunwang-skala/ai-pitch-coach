// layouts/MainLayout.tsx — 제안 밖 화면의 틀 (헤더에 로고 + 프로필)
import { Outlet } from 'react-router';
import { Layout, RouteMotion } from '@/components';
import { paths } from '@/paths';
import { MainCoach } from './CoachLauncher';
import { HeaderProfile } from './HeaderProfile';

export function MainLayout() {
  return (
    <Layout homeTo={paths.proposals()} actions={<HeaderProfile />}>
      <RouteMotion>
        <Outlet />
      </RouteMotion>
      {/* 오른쪽 아래 AI 코치 — 제안 밖이라 근거 리포트가 없어 잠긴 채로 열림 */}
      <MainCoach />
    </Layout>
  );
}
