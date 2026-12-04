// pages/Settings/components/NotificationSettingsDialog.tsx — 알림 설정 창 (헤더 프로필 메뉴 '알림 설정')
// 따로 화면으로 가지 않고 지금 화면 위에 창으로 띄움 (12/4 QA 2번). 모양은 회원 탈퇴 확인 창과 같은 틀
// 분석 끝남 알림(헤더 종) · 브라우저 알림(시스템 알림) 켜고 끄기. 브라우저에 사용자별로 저장 (백엔드 없음)
import { useEffect, useRef, useState } from 'react';
import { useNotificationSettings } from '@/hooks/useNotificationSettings';
import { browserPermission, requestBrowserPermission } from '@/lib/browserNotification';
import {
  browserPermissionProblem,
  browserSwitchAfterRequest,
  isBrowserNoticeOn,
  type BrowserPermission,
  type NotificationSettings,
} from '../notificationRules';
import pageStyles from '../SettingsPage.module.css';
import styles from './WithdrawDialog.module.css';

interface NotificationSettingsDialogProps {
  userId: number;
  onClose: () => void;
}

export function NotificationSettingsDialog({ userId, onClose }: NotificationSettingsDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const { settings, update } = useNotificationSettings(userId);
  // 권한은 브라우저가 들고 있음. 스위치를 눌러 물은 뒤 다시 읽음
  const [permission, setPermission] = useState<BrowserPermission>(browserPermission);
  const [isAsking, setIsAsking] = useState(false);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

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
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="notice-settings-title"
      onClose={onClose}
      // 창 밖(뒤 배경)을 누르면 닫힘 — 확인할 것이 없는 설정 창이라
      onClick={(event) => {
        if (event.target === event.currentTarget) dialogRef.current?.close();
      }}
    >
      <header className={styles.header}>
        <h2 id="notice-settings-title" className={styles.title}>
          알림 설정
        </h2>
        <button type="button" className={styles.close} onClick={() => dialogRef.current?.close()}>
          닫기
        </button>
      </header>
      <NotificationSettingsView
        settings={settings}
        permission={permission}
        isAsking={isAsking}
        onToggleBell={() => update({ analysisBell: !settings.analysisBell })}
        onToggleBrowser={() => void toggleBrowser()}
      />
    </dialog>
  );
}

interface NotificationSettingsViewProps {
  settings: NotificationSettings;
  permission: BrowserPermission;
  isAsking: boolean; // 브라우저 권한 창이 떠 있는 동안
  onToggleBell: () => void;
  onToggleBrowser: () => void;
}

// 스위치 두 줄 (시험에서 설정·권한을 바꿔 그려 봄)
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
    <div className={pageStyles.switchList}>
      <div className={pageStyles.switchRow}>
        <span className={pageStyles.switchName} id="notice-bell">
          분석 끝남 알림
        </span>
        <button
          type="button"
          role="switch"
          className={pageStyles.switch}
          aria-checked={settings.analysisBell}
          aria-labelledby="notice-bell"
          onClick={onToggleBell}
        />
      </div>
      <div className={pageStyles.switchRow}>
        <div className={pageStyles.switchText}>
          <span className={pageStyles.switchName} id="notice-browser">
            브라우저 알림
          </span>
          {problem !== null && <span className={pageStyles.error}>{problem}</span>}
        </div>
        <button
          type="button"
          role="switch"
          className={pageStyles.switch}
          aria-checked={browserOn}
          aria-labelledby="notice-browser"
          disabled={permission === 'unsupported' || isAsking}
          onClick={onToggleBrowser}
        />
      </div>
    </div>
  );
}
