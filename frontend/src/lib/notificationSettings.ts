// src/lib/notificationSettings.ts — 알림 설정을 브라우저 저장소에 사용자별로 보관 (규칙은 pages/Settings/notificationRules.ts)
// 다른 탭에서 바꿔도 따라감 (storage 이벤트)
import {
  isNotificationStorageKey,
  notificationStorageKey,
  type NotificationSettings,
} from '@/pages/Settings/notificationRules';

const listeners = new Set<() => void>();

function notify() {
  listeners.forEach((listener) => listener());
}

// useSyncExternalStore가 같은 값인지 비교할 수 있게 글자 그대로 돌려줌 (읽는 쪽에서 parseNotificationSettings)
// 저장소를 못 쓰는 환경(사생활 보호 창 등)에서는 null → 기본값
export function getNotificationSettingsRaw(userId: number): string | null {
  try {
    return window.localStorage.getItem(notificationStorageKey(userId));
  } catch {
    return null;
  }
}

export function subscribeNotificationSettings(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function saveNotificationSettings(userId: number, settings: NotificationSettings): void {
  try {
    window.localStorage.setItem(notificationStorageKey(userId), JSON.stringify(settings));
  } catch {
    // 저장소를 못 쓰면 저장하지 않음 (기본값으로 보임)
  }
  notify();
}

// 회원 탈퇴 뒤 그 사용자의 설정을 지움
export function clearNotificationSettings(userId: number): void {
  try {
    window.localStorage.removeItem(notificationStorageKey(userId));
  } catch {
    // 저장소를 못 쓰면 지울 것도 없음
  }
  notify();
}

if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === null || isNotificationStorageKey(event.key)) notify();
  });
}
