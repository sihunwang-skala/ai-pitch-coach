// src/paths.ts — 화면 주소를 만드는 함수 모음 (화면·틀에서는 주소 문자열을 직접 쓰지 않고 이것만 사용)
import type { QaReportTarget } from '@/lib/qaReportTarget';

// 회원가입을 열었는지 - 기본은 엶. 빌드할 때 VITE_SIGNUP_ENABLED=false면 닫음 (백엔드 AUTH_SIGNUP_ENABLED와 같이)
// 닫혀 있으면 '무료로 시작'은 로그인으로 가고 회원가입 링크·화면은 숨김
export const SIGNUP_ENABLED = import.meta.env.VITE_SIGNUP_ENABLED !== 'false';

export const paths = {
  // 로그인 전 화면
  landing: () => '/',
  login: () => '/login',
  loginWithSocialError: () => '/login?error=oauth', // 간편 로그인 실패 문구를 띄운 로그인
  signup: () => '/signup',
  start: () => (SIGNUP_ENABLED ? '/signup' : '/login'), // '무료로 시작' 버튼이 가는 곳
  authCallback: () => '/auth/callback', // 간편 로그인에서 돌아오는 주소 (백엔드가 이리로 보냄)
  pricing: () => '/pricing',

  // 제안 밖
  proposals: () => '/proposals',
  accountSettings: () => '/settings/account', // 헤더 프로필 메뉴 '계정 설정'
  notificationSettings: () => '/settings/notifications', // 헤더 프로필 메뉴 '알림 설정'

  // 제안 안 — 상단 메뉴 순서 (홈 · 자료 올리기 · 발표 스크립트 · 발표 리허설 · 질의응답 연습 · 리포트)
  home: (proposalId: number) => `/proposals/${proposalId}`,
  documents: (proposalId: number) => `/proposals/${proposalId}/documents`,
  script: (proposalId: number) => `/proposals/${proposalId}/script`,
  rehearsal: (proposalId: number) => `/proposals/${proposalId}/rehearsal`,
  // 발표 리허설 안 — 장치 확인(rehearsal) → 실시간 발표 / 영상 올리기 (분석 중은 그 화면 위의 창)
  rehearsalLive: (proposalId: number) => `/proposals/${proposalId}/rehearsal/live`,
  rehearsalUpload: (proposalId: number) => `/proposals/${proposalId}/rehearsal/upload`,
  qa: (proposalId: number) => `/proposals/${proposalId}/qa`,
  qaPractice: (proposalId: number) => `/proposals/${proposalId}/qa/practice`,

  // 리포트 탭 (발표 리포트 · 질의응답 리포트 · 회차 비교)
  report: (proposalId: number, attemptId: number) =>
    `/proposals/${proposalId}/attempts/${attemptId}/report`,
  qaReport: (proposalId: number, target?: QaReportTarget) => {
    const path = `/proposals/${proposalId}/qa-report`;
    if (!target) return path;
    return (
      path + '?' + new URLSearchParams({ talkId: target.talkId, practice: String(target.practice) })
    );
  },
  qaSavedReport: (proposalId: number, reportId: number) =>
    `/proposals/${proposalId}/qa-report?report=${reportId}`,
  compare: (proposalId: number) => `/proposals/${proposalId}/compare`,

  // 예전 이름 — 제안 카드가 쓰고 있어서 남겨 둠. 제안을 열면 제안 홈으로 감
  overview: (proposalId: number) => `/proposals/${proposalId}`,
};
