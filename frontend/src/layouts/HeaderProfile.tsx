// layouts/HeaderProfile.tsx — 헤더 오른쪽 (알림 버튼 + 프로필). 로그인한 사용자가 없으면 아무것도 안 보임
import { useNavigate } from 'react-router';
import { ProfileChip } from '@/components';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { signOut } from '@/lib/session';
import { paths } from '@/paths';
import styles from './HeaderProfile.module.css';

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
      {/* 알림 목록은 아직 없음 */}
      <button className={styles.bell} type="button" aria-label="알림" disabled>
        <svg viewBox="0 0 18 18" width="18" height="18" aria-hidden="true">
          <path
            d="M9 2.5a4.5 4.5 0 0 0-4.5 4.5v2.6L3 12.5h12l-1.5-2.9V7A4.5 4.5 0 0 0 9 2.5Zm-1.6 12a1.7 1.7 0 0 0 3.2 0"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>
      <ProfileChip name={user.name} role={user.role} email={user.email} onLogout={handleLogout} />
    </>
  );
}
