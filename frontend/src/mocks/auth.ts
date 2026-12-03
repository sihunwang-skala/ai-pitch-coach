// 로그인·회원가입 개발용 가짜 데이터 — 백엔드 /api/auth 응답과 같은 모양 (새로 고치면 가입한 계정은 사라짐)
import { ApiError } from '@/api/client';
import { MOCK_ACCOUNTS } from '@/mocks/user';
import type {
  AuthUser,
  ChangePasswordRequest,
  LoginRequest,
  SignupRequest,
  SocialProvider,
  UpdateMeRequest,
  WithdrawRequest,
} from '@/types/api';

interface MockUser extends AuthUser {
  password: string | null; // 간편 로그인 계정은 비밀번호 없음
}

const SOCIAL_USERS: Record<SocialProvider, AuthUser> = {
  google: { userId: 101, name: '구글 사용자', email: 'google@captainq.dev', provider: 'GOOGLE' },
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

// ── 계정 설정 ── 진짜 서버는 쿠키로 사용자를 앎. 가짜는 브라우저에 저장한 로그인(lib/session.ts와 같은 칸)을 읽음
const SESSION_KEY = 'captainq.session';
const UNAUTHORIZED = () => new ApiError(401, 'UNAUTHORIZED', '로그인이 필요해요');
const PASSWORD_MISMATCH = () => new ApiError(400, 'PASSWORD_MISMATCH', '비밀번호가 맞지 않아요');

function sessionUser(): AuthUser | null {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(SESSION_KEY) ?? 'null');
    if (typeof value !== 'object' || value === null || !('user' in value)) return null;
    return value.user as AuthUser;
  } catch {
    return null;
  }
}

// 지금 로그인한 가짜 사용자. 새로 고쳐서 목록에 없는 계정(구글·새로 가입)은 로그인 정보로 다시 넣음 (비밀번호는 모름 = null)
function currentMockUser(): MockUser | null {
  const user = sessionUser();
  if (user === null) return null;
  const found = getUsers().find((item) => item.userId === user.userId);
  if (found !== undefined) return found;
  const restored: MockUser = { ...user, password: null };
  users.push(restored);
  return restored;
}

// 비밀번호를 모르는 이메일 계정(새로 고쳐서 가입 정보가 사라짐)은 아무 비밀번호나 맞다고 봄
function passwordMatches(user: MockUser, password: string | undefined): boolean {
  if (user.password === null) return password !== undefined && password !== '';
  return user.password === password;
}

export function mockUpdateMe(body: UpdateMeRequest): Promise<AuthUser> {
  const user = currentMockUser();
  if (user === null) return Promise.reject(UNAUTHORIZED());
  const name = body.name.trim();
  if (name === '' || name.length > 50) {
    return Promise.reject(new ApiError(400, 'INVALID_INPUT', '이름을 확인해 주세요'));
  }
  user.name = name;
  return delay(toAuthUser(user));
}

export function mockChangePassword(body: ChangePasswordRequest): Promise<void> {
  const user = currentMockUser();
  if (user === null) return Promise.reject(UNAUTHORIZED());
  if (user.provider !== 'EMAIL') {
    return Promise.reject(
      new ApiError(409, 'PASSWORD_NOT_SET', '구글로 가입한 계정은 비밀번호를 바꿀 수 없어요'),
    );
  }
  if (!passwordMatches(user, body.currentPassword)) return Promise.reject(PASSWORD_MISMATCH());
  user.password = body.newPassword;
  return delay(undefined);
}

export function mockWithdraw(body: WithdrawRequest): Promise<void> {
  const user = currentMockUser();
  if (user === null) return Promise.reject(UNAUTHORIZED());
  if (user.provider === 'EMAIL' && !passwordMatches(user, body.password)) {
    return Promise.reject(PASSWORD_MISMATCH());
  }
  users.splice(users.indexOf(user), 1);
  return delay(undefined);
}
