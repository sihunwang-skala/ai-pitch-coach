// layouts/MainLayout.tsx — 제안 밖 화면의 틀 (헤더에 로고 + 프로필)
import { Outlet } from 'react-router';
import { Layout } from '@/components';
import { paths } from '@/paths';
import { HeaderProfile } from './HeaderProfile';

export function MainLayout() {
  return (
    <Layout homeTo={paths.proposals()} actions={<HeaderProfile />}>
      <Outlet />
    </Layout>
  );
}
