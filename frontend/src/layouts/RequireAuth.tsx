// layouts/RequireAuth.tsx — 로그인해야 볼 수 있는 화면을 감싸는 틀. 로그인 안 했으면 로그인 화면으로 보냄
// 회원 탈퇴로 로그인이 지워졌으면 랜딩으로 (lib/session.ts getSignedOutPath)
import { Navigate, Outlet } from 'react-router';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { getSignedOutPath } from '@/lib/session';
import { paths } from '@/paths';

export function RequireAuth() {
  const user = useCurrentUser();
  if (user === null) return <Navigate to={getSignedOutPath() ?? paths.login()} replace />;
  return <Outlet />;
}
