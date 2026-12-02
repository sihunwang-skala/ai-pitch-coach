// 로그인·회원가입 개발용 가짜 데이터 — 백엔드 /api/auth 응답과 같은 모양 (새로 고치면 가입한 계정은 사라짐)
import { ApiError } from '@/api/client';
import { MOCK_ACCOUNTS } from '@/mocks/user';
import type { AuthUser, LoginRequest, SignupRequest, SocialProvider } from '@/types/api';

interface MockUser extends AuthUser {
  password: string | null; // 간편 로그인 계정은 비밀번호 없음
}

const SOCIAL_USERS: Record<SocialProvider, AuthUser> = {
  google: { userId: 101, name: '구글 사용자', email: 'google@captainq.dev', provider: 'GOOGLE' },
  kakao: { userId: 102, name: '카카오 사용자', email: 'kakao@captainq.dev', provider: 'KAKAO' },
  naver: { userId: 103, name: '네이버 사용자', email: 'naver@captainq.dev', provider: 'NAVER' },
};

const users: MockUser[] = [];
let nextId = 200;

// 계정 5개는 서버에도 있어서 가짜 데이터에도 처음부터 넣어 둠 (처음 부를 때 한 번)
function getUsers(): MockUser[] {
  if (users.length === 0) {
    MOCK_ACCOUNTS.forEach((account, index) => {
      users.push({
        userId: index + 1,
        name: account.name,
        email: account.email,
        provider: 'EMAIL',
        password: account.password,
      });
    });
  }
  return users;
}

function delay<T>(value: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), 300));
}

function toAuthUser(user: MockUser): AuthUser {
  return { userId: user.userId, name: user.name, email: user.email, provider: user.provider };
}

// 진짜 서버라면 구글 등을 거쳐 /auth/callback으로 돌아옴. 가짜는 바로 돌아오고 어느 서비스인지 주소에 적음
export function mockSocialCallbackUrl(provider: SocialProvider): string {
  return `/auth/callback?mock=${provider}`;
}

export function mockGetMe(provider?: SocialProvider): Promise<AuthUser> {
  if (provider === undefined) {
    return Promise.reject(new ApiError(401, 'UNAUTHORIZED', '로그인이 필요해요'));
  }
  return delay({ ...SOCIAL_USERS[provider] });
}

export function mockSignup(body: SignupRequest): Promise<AuthUser> {
  const email = body.email.trim();
  if (getUsers().some((user) => user.email === email)) {
    return Promise.reject(new ApiError(409, 'EMAIL_ALREADY_EXISTS', '이미 가입한 이메일이에요'));
  }
  const user: MockUser = {
    userId: nextId++,
    name: body.name.trim(),
    email,
    provider: 'EMAIL',
    password: body.password,
  };
  users.push(user);
  return delay(toAuthUser(user));
}

export function mockLogin(body: LoginRequest): Promise<AuthUser> {
  const user = getUsers().find((item) => item.email === body.email.trim());
  if (user === undefined || user.password !== body.password) {
    return Promise.reject(
      new ApiError(401, 'INVALID_CREDENTIALS', '이메일 또는 비밀번호가 맞지 않아요'),
    );
  }
  return delay(toAuthUser(user));
}

export function mockLogout(): Promise<void> {
  return delay(undefined);
}
