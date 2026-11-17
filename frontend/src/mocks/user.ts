// src/mocks/user.ts — 미리 넣어 둔 계정 5개 (회원가입 없이 이 계정으로만 로그인)
// 백엔드 로그인(auth)이 생기면 이 파일은 지우고 서버에 맡김. 비밀번호는 개발용 예시 값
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
