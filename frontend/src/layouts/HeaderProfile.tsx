// layouts/HeaderProfile.tsx — 헤더 오른쪽 (알림 버튼 + 프로필). 로그인한 사용자가 없으면 아무것도 안 보임
import { useNavigate } from 'react-router';
import { ProfileChip } from '@/components';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { signOut } from '@/lib/session';
import { paths } from '@/paths';
import { HeaderNotifications } from './HeaderNotifications';

export function HeaderProfile() {
  const user = useCurrentUser();
  const navigate = useNavigate();
  if (user === null) return null;

  function handleLogout() {
    signOut();
    navigate(paths.login());
  }

  return (
    <>
      <HeaderNotifications />
      <ProfileChip name={user.name} role={user.role} email={user.email} onLogout={handleLogout} />
    </>
  );
}
