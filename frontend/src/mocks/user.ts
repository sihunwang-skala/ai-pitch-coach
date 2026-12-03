// 로컬 시연과 가짜 데이터 모드용 계정. 운영에서는 사용할 수 없다.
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
