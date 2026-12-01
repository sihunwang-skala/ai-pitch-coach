// layouts/RootPage.tsx — 첫 주소(/). 로그인했으면 내 제안으로, 아니면 랜딩 페이지
import { Navigate } from 'react-router';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { LandingPage } from '@/pages/Landing/LandingPage';
import { paths } from '@/paths';

export function RootPage() {
  const user = useCurrentUser();
  if (user !== null) return <Navigate to={paths.proposals()} replace />;
  return <LandingPage />;
}
