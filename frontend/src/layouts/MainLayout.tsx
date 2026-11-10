// layouts/MainLayout.tsx — 제안 밖 화면의 틀 (헤더에 로고만)
import { Outlet } from 'react-router';
import { Layout } from '@/components';

export function MainLayout() {
  return (
    <Layout>
      <Outlet />
    </Layout>
  );
}
