// pages/Settings/notificationRules.ts — 알림 설정 규칙 (브라우저에 사용자별로 저장, 백엔드 없음)
// - 분석 끝남 알림: 헤더 종(HeaderNotifications)에 분석이 끝나거나 실패한 회차를 보일지. 기본은 켬 (지금까지처럼)
// - 브라우저 알림: 같은 때 시스템 알림(Notification API)을 띄울지. 기본은 끔, 켤 때 브라우저 권한을 받아야 켜짐

export interface NotificationSettings {
  analysisBell: boolean;
  browser: boolean;
}

export const DEFAULT_NOTIFICATION_SETTINGS: NotificationSettings = {
  analysisBell: true,
  browser: false,
};

// 브라우저 권한 (Notification.permission) + 알림을 못 쓰는 브라우저
export type BrowserPermission = 'granted' | 'denied' | 'default' | 'unsupported';

const STORAGE_PREFIX = 'captainq.notifications.';

export function notificationStorageKey(userId: number): string {
  return `${STORAGE_PREFIX}${userId}`;
}

export function isNotificationStorageKey(key: string): boolean {
  return key.startsWith(STORAGE_PREFIX);
}

// 저장해 둔 글자를 설정으로 읽음. 없거나 망가졌으면 기본값, 모르는 칸은 버리고 빠진 칸은 기본값으로
export function parseNotificationSettings(raw: string | null): NotificationSettings {
  if (raw === null || raw === '') return DEFAULT_NOTIFICATION_SETTINGS;
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== 'object' || value === null) return DEFAULT_NOTIFICATION_SETTINGS;
    return {
      analysisBell:
        'analysisBell' in value && typeof value.analysisBell === 'boolean'
          ? value.analysisBell
          : DEFAULT_NOTIFICATION_SETTINGS.analysisBell,
      browser:
        'browser' in value && typeof value.browser === 'boolean'
          ? value.browser
          : DEFAULT_NOTIFICATION_SETTINGS.browser,
    };
  } catch {
    return DEFAULT_NOTIFICATION_SETTINGS;
  }
}

// 브라우저 알림 스위치가 켜져 보이는지 = 켜 두었고 지금도 권한이 있음 (나중에 브라우저에서 권한을 거두면 꺼져 보임)
export function isBrowserNoticeOn(
  settings: NotificationSettings,
  permission: BrowserPermission,
): boolean {
  return settings.browser && permission === 'granted';
}

// 스위치를 켜려고 권한을 물은 뒤: 허락받았을 때만 켬 (거부·닫음·못 씀이면 꺼진 채)
export function browserSwitchAfterRequest(result: BrowserPermission): boolean {
  return result === 'granted';
}

// 스위치를 켤 수 없는 까닭 (켤 수 있으면 null)
export function browserPermissionProblem(permission: BrowserPermission): string | null {
  if (permission === 'unsupported') return '이 브라우저는 알림을 지원하지 않아요';
  if (permission === 'denied') return '브라우저에서 알림을 막아 두었어요';
  return null;
}
