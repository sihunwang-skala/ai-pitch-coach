// src/hooks/useNotificationSettings.ts — 이 사용자의 알림 설정 (브라우저 저장소, lib/notificationSettings.ts)
import { useCallback, useMemo, useSyncExternalStore } from 'react';
import {
  getNotificationSettingsRaw,
  saveNotificationSettings,
  subscribeNotificationSettings,
} from '@/lib/notificationSettings';
import {
  parseNotificationSettings,
  type NotificationSettings,
} from '@/pages/Settings/notificationRules';

export function useNotificationSettings(userId: number) {
  const raw = useSyncExternalStore(subscribeNotificationSettings, () =>
    getNotificationSettingsRaw(userId),
  );
  const settings = useMemo(() => parseNotificationSettings(raw), [raw]);
  // 바꾼 칸만 넘기면 나머지는 지금 값 그대로 저장
  const update = useCallback(
    (patch: Partial<NotificationSettings>) => {
      const latest = parseNotificationSettings(getNotificationSettingsRaw(userId));
      saveNotificationSettings(userId, { ...latest, ...patch });
    },
    [userId],
  );
  return { settings, update };
}
