// layouts/HeaderProfile.tsx — 헤더 오른쪽 (알림 버튼 + 프로필). 로그인한 사용자가 없으면 아무것도 안 보임
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { ProfileChip, Toast } from '@/components';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { useToast } from '@/hooks/useToast';
import { signOut } from '@/lib/session';
import { paths } from '@/paths';
import { NotificationSettingsDialog } from '@/pages/Settings/components/NotificationSettingsDialog';
import { HeaderNotifications } from './HeaderNotifications';

const LOGOUT_FAILED_MESSAGE = '로그아웃하지 못했어요. 다시 시도해 주세요';

export function HeaderProfile() {
  const user = useCurrentUser();
  const navigate = useNavigate();
  const { toast, showToast } = useToast();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [isNoticeOpen, setIsNoticeOpen] = useState(false); // 알림 설정 창
  if (user === null) return null;

  // 서버가 로그아웃을 확인해 준 뒤에만 로그인 화면으로 감. 실패하면 로그인된 채로 두고 다시 누를 수 있게
  async function handleLogout() {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    const result = await signOut();
    setIsLoggingOut(false);
    if (result === 'ok') {
      navigate(paths.login());
      return;
    }
    showToast(LOGOUT_FAILED_MESSAGE);
  }

  return (
    <>
      <HeaderNotifications userId={user.userId} />
      <ProfileChip
        name={user.name}
        role={user.role}
        email={user.email}
        accountSettingsTo={paths.accountSettings()}
        onOpenNotificationSettings={() => setIsNoticeOpen(true)}
        onLogout={() => void handleLogout()}
      />
      {isNoticeOpen && (
        <NotificationSettingsDialog userId={user.userId} onClose={() => setIsNoticeOpen(false)} />
      )}
      {toast !== null && <Toast message={toast} />}
    </>
  );
}
