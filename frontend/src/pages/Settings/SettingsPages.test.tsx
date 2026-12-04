// 계정 설정 · 알림 설정 화면 — 로그인 방식·설정·권한에 따라 그려지는 글자를 확인
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { CurrentUser } from '@/hooks/useCurrentUser';
import { AccountSettings } from './AccountSettingsPage';
import { NotificationSettingsView } from './components/NotificationSettingsDialog';
import type { BrowserPermission, NotificationSettings } from './notificationRules';

const EMAIL_USER: CurrentUser = {
  userId: 1,
  name: '사용자1',
  role: '발표자',
  email: 'user1@captainq.dev',
  provider: 'EMAIL',
};
const GOOGLE_USER: CurrentUser = { ...EMAIL_USER, userId: 101, provider: 'GOOGLE' };

function render(user: CurrentUser) {
  return renderToStaticMarkup(<AccountSettings user={user} />);
}

describe('계정 설정', () => {
  it('이메일 계정은 이름·이메일·로그인 방식과 비밀번호 바꾸기·탈퇴를 보인다', () => {
    const html = render(EMAIL_USER);
    expect(html).toContain('계정 설정');
    expect(html).toContain('value="사용자1"');
    expect(html).toContain('user1@captainq.dev');
    expect(html).toContain('로그인 방식');
    expect(html).toContain('이메일');
    expect(html).toContain('비밀번호 바꾸기');
    expect(html).toContain('새 비밀번호 확인');
    expect(html).toContain('탈퇴하기');
  });

  it('구글 계정은 비밀번호 칸을 숨긴다', () => {
    const html = render(GOOGLE_USER);
    expect(html).toContain('구글');
    expect(html).not.toContain('비밀번호 바꾸기');
    expect(html).not.toContain('지금 비밀번호');
    expect(html).toContain('탈퇴하기');
  });

  it('화면에 내부 번호·영어 이름을 보이지 않는다', () => {
    const html = render(GOOGLE_USER);
    expect(html).not.toContain('GOOGLE');
    expect(html).not.toContain('101');
  });
});

describe('알림 설정', () => {
  function render(settings: NotificationSettings, permission: BrowserPermission) {
    return renderToStaticMarkup(
      <NotificationSettingsView
        settings={settings}
        permission={permission}
        isAsking={false}
        onToggleBell={() => {}}
        onToggleBrowser={() => {}}
      />,
    );
  }

  // 스위치 두 개의 켜짐 상태 (위에서부터 분석 끝남 · 브라우저)
  function switches(html: string): string[] {
    return [...html.matchAll(/role="switch"[^>]*aria-checked="(true|false)"/g)].map((m) => m[1]);
  }

  it('기본은 분석 끝남 알림만 켜져 있다', () => {
    const html = render({ analysisBell: true, browser: false }, 'default');
    expect(html).toContain('분석 끝남 알림');
    expect(html).toContain('브라우저 알림');
    expect(switches(html)).toEqual(['true', 'false']);
  });

  it('브라우저 알림을 켜 두었어도 권한이 막혀 있으면 꺼진 채로 까닭을 보인다', () => {
    const html = render({ analysisBell: false, browser: true }, 'denied');
    expect(switches(html)).toEqual(['false', 'false']);
    expect(html).toContain('브라우저에서 알림을 막아 두었어요');
  });

  it('권한이 있으면 켜져 보인다', () => {
    expect(switches(render({ analysisBell: true, browser: true }, 'granted'))).toEqual([
      'true',
      'true',
    ]);
  });

  it('알림을 못 쓰는 브라우저면 스위치를 끈다', () => {
    const html = render({ analysisBell: true, browser: false }, 'unsupported');
    expect(html).toContain('이 브라우저는 알림을 지원하지 않아요');
    expect(html).toMatch(/aria-labelledby="notice-browser" disabled=""/);
  });
});
