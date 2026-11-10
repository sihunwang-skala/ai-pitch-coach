// layouts/HeaderProfile.tsx — 헤더 오른쪽 프로필. 로그인한 사용자가 없으면 아무것도 안 보임
import { ProfileChip } from '@/components';
import { useCurrentUser } from '@/hooks/useCurrentUser';

export function HeaderProfile() {
  const user = useCurrentUser();
  if (user === null) return null;

  return <ProfileChip name={user.name} role={user.role} email={user.email} />;
}
