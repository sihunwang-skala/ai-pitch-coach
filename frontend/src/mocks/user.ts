// src/mocks/user.ts — 미리 넣어 둔 계정 5개 (서버에도 같은 계정이 있음, 백엔드 DemoAccountSeeder가 서버 켤 때 없으면 만듦. 운영은 AUTH_DEMO_PASSWORD 비밀번호)
// 가짜 데이터 모드(src/mocks/auth.ts)의 로그인 대조와 개발 서버 로그인 화면의 '테스트 계정'에서만 씀 → 배포 빌드에는 들어가지 않음
// 비밀번호는 개발용 예시 값 (운영 서버 계정은 다른 비밀번호)
export interface MockAccount {
  email: string;
  password: string;
  name: string;
  role: string;
}

export const MOCK_ACCOUNTS: MockAccount[] = [
  { email: 'user1@captainq.dev', password: 'captainq1!', name: '사용자1', role: '발표자' },
  { email: 'user2@captainq.dev', password: 'captainq2!', name: '사용자2', role: '발표자' },
  { email: 'user3@captainq.dev', password: 'captainq3!', name: '사용자3', role: '발표자' },
  { email: 'user4@captainq.dev', password: 'captainq4!', name: '사용자4', role: '발표자' },
  { email: 'user5@captainq.dev', password: 'captainq5!', name: '사용자5', role: '발표자' },
];
