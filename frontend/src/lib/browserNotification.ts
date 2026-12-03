// src/lib/browserNotification.ts — 브라우저 시스템 알림 (Notification API). 켜고 끄는 설정은 알림 설정 화면
import type { BrowserPermission } from '@/pages/Settings/notificationRules';

function isSupported(): boolean {
  return typeof window !== 'undefined' && 'Notification' in window;
}

// 지금 권한. 알림을 못 쓰는 브라우저면 'unsupported'
export function browserPermission(): BrowserPermission {
  if (!isSupported()) return 'unsupported';
  return window.Notification.permission;
}

// 권한을 물음 (사용자가 스위치를 눌렀을 때만 부름 — 브라우저가 사용자 동작 없이 묻는 것을 막음)
export async function requestBrowserPermission(): Promise<BrowserPermission> {
  if (!isSupported()) return 'unsupported';
  try {
    return await window.Notification.requestPermission();
  } catch {
    return 'denied';
  }
}

// 시스템 알림을 띄움. 누르면 이 탭을 앞으로 가져오고 onClick
// 모바일 크롬처럼 페이지에서 바로 만들 수 없는 브라우저는 조용히 넘어감 (헤더 종 알림은 그대로 보임)
export function showBrowserNotification(
  title: string,
  options: { body?: string; tag: string; onClick: () => void },
): void {
  if (browserPermission() !== 'granted') return;
  try {
    const notification = new window.Notification(title, { body: options.body, tag: options.tag });
    notification.onclick = () => {
      window.focus();
      options.onClick();
      notification.close();
    };
  } catch {
    // 만들 수 없는 브라우저
  }
}
