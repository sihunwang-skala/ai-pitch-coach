// pages/Settings/notificationRules.test.ts — 알림 설정 규칙 (저장 형식 · 브라우저 권한)
import { describe, expect, it } from 'vitest';
import {
  browserPermissionProblem,
  browserSwitchAfterRequest,
  DEFAULT_NOTIFICATION_SETTINGS,
  isBrowserNoticeOn,
  isNotificationStorageKey,
  notificationStorageKey,
  parseNotificationSettings,
} from './notificationRules';

describe('저장', () => {
  it('사용자마다 다른 칸에 저장한다', () => {
    expect(notificationStorageKey(3)).not.toBe(notificationStorageKey(4));
    expect(isNotificationStorageKey(notificationStorageKey(3))).toBe(true);
    expect(isNotificationStorageKey('captainq.session')).toBe(false);
  });

  it('저장한 적 없으면 분석 끝남 알림은 켜고 브라우저 알림은 끈다', () => {
    expect(parseNotificationSettings(null)).toEqual({ analysisBell: true, browser: false });
    expect(DEFAULT_NOTIFICATION_SETTINGS).toEqual({ analysisBell: true, browser: false });
  });

  it('저장한 값을 읽고, 망가졌거나 빠진 칸은 기본값으로', () => {
    expect(parseNotificationSettings('{"analysisBell":false,"browser":true}')).toEqual({
      analysisBell: false,
      browser: true,
    });
    expect(parseNotificationSettings('{"browser":true}')).toEqual({
      analysisBell: true,
      browser: true,
    });
    expect(parseNotificationSettings('{"analysisBell":"no"}')).toEqual(
      DEFAULT_NOTIFICATION_SETTINGS,
    );
    expect(parseNotificationSettings('not json')).toEqual(DEFAULT_NOTIFICATION_SETTINGS);
    expect(parseNotificationSettings('null')).toEqual(DEFAULT_NOTIFICATION_SETTINGS);
  });
});

describe('브라우저 알림', () => {
  const ON = { analysisBell: true, browser: true };

  it('켜 두었고 권한이 있을 때만 켜진 것으로 본다', () => {
    expect(isBrowserNoticeOn(ON, 'granted')).toBe(true);
    expect(isBrowserNoticeOn(ON, 'denied')).toBe(false);
    expect(isBrowserNoticeOn(ON, 'default')).toBe(false);
    expect(isBrowserNoticeOn({ ...ON, browser: false }, 'granted')).toBe(false);
  });

  it('권한을 물은 뒤 허락받았을 때만 켠다', () => {
    expect(browserSwitchAfterRequest('granted')).toBe(true);
    expect(browserSwitchAfterRequest('denied')).toBe(false);
    expect(browserSwitchAfterRequest('default')).toBe(false);
    expect(browserSwitchAfterRequest('unsupported')).toBe(false);
  });

  it('막혔거나 못 쓰는 브라우저면 까닭을 보인다', () => {
    expect(browserPermissionProblem('granted')).toBeNull();
    expect(browserPermissionProblem('default')).toBeNull();
    expect(browserPermissionProblem('denied')).toBe('브라우저에서 알림을 막아 두었어요');
    expect(browserPermissionProblem('unsupported')).toBe('이 브라우저는 알림을 지원하지 않아요');
  });
});
