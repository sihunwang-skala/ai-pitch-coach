// pages/Settings/NotificationSettingsPage.tsx — 알림 설정 (헤더 프로필 메뉴, QA 피드백 16번)
// 분석 끝남 알림(헤더 종) · 브라우저 알림(시스템 알림) 켜고 끄기. 브라우저에 사용자별로 저장 (백엔드 없음)
import { useState } from 'react';
import { Card, PageHero } from '@/components';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { useNotificationSettings } from '@/hooks/useNotificationSettings';
import { browserPermission, requestBrowserPermission } from '@/lib/browserNotification';
import {
  browserPermissionProblem,
  browserSwitchAfterRequest,
  isBrowserNoticeOn,
  type BrowserPermission,
  type NotificationSettings,
} from './notificationRules';
import styles from './SettingsPage.module.css';

export function NotificationSettingsPage() {
  const user = useCurrentUser();
  if (user === null) return null; // RequireAuth가 로그인 화면으로 보냄
  return <NotificationSettingsForm userId={user.userId} />;
}

function NotificationSettingsForm({ userId }: { userId: number }) {
  const { settings, update } = useNotificationSettings(userId);
  // 권한은 브라우저가 들고 있음. 스위치를 눌러 물은 뒤 다시 읽음
  const [permission, setPermission] = useState<BrowserPermission>(browserPermission);
  const [isAsking, setIsAsking] = useState(false);

  async function toggleBrowser() {
    if (isBrowserNoticeOn(settings, permission)) {
      update({ browser: false });
      return;
    }
    setIsAsking(true);
    // 이미 허락했으면 다시 묻지 않음 (requestPermission이 바로 granted를 돌려줌)
    const result = await requestBrowserPermission();
    setIsAsking(false);
    setPermission(result);
    update({ browser: browserSwitchAfterRequest(result) });
  }

  return (
    <NotificationSettingsView
      settings={settings}
      permission={permission}
      isAsking={isAsking}
      onToggleBell={() => update({ analysisBell: !settings.analysisBell })}
      onToggleBrowser={() => void toggleBrowser()}
    />
  );
}

interface NotificationSettingsViewProps {
  settings: NotificationSettings;
  permission: BrowserPermission;
  isAsking: boolean; // 브라우저 권한 창이 떠 있는 동안
  onToggleBell: () => void;
  onToggleBrowser: () => void;
}

// 화면 모양만 (시험에서 설정·권한을 바꿔 그려 봄)
export function NotificationSettingsView({
  settings,
  permission,
  isAsking,
  onToggleBell,
  onToggleBrowser,
}: NotificationSettingsViewProps) {
  const browserOn = isBrowserNoticeOn(settings, permission);
  const problem = browserPermissionProblem(permission);

  return (
    <PageHero title="알림 설정">
      <div className={styles.column}>
        <Card title="알림">
          <div className={styles.switchRow}>
            <span className={styles.switchName} id="notice-bell">
              분석 끝남 알림
            </span>
            <button
              type="button"
              role="switch"
              className={styles.switch}
              aria-checked={settings.analysisBell}
              aria-labelledby="notice-bell"
              onClick={onToggleBell}
            />
          </div>
          <div className={styles.switchRow}>
            <div className={styles.switchText}>
              <span className={styles.switchName} id="notice-browser">
                브라우저 알림
              </span>
              {problem !== null && <span className={styles.error}>{problem}</span>}
            </div>
            <button
              type="button"
              role="switch"
              className={styles.switch}
              aria-checked={browserOn}
              aria-labelledby="notice-browser"
              disabled={permission === 'unsupported' || isAsking}
              onClick={onToggleBrowser}
            />
          </div>
        </Card>
      </div>
    </PageHero>
  );
}
