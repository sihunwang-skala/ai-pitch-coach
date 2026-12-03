// pages/Settings/accountRules.ts — 계정 설정 화면의 규칙 (이름 저장 · 비밀번호 바꾸기 · 탈퇴 버튼을 누를 수 있는지)
// 새 비밀번호 규칙은 회원가입과 같음 (signupRules.isValidPassword · 백엔드 SignupRequest·ChangePasswordRequest)
import { isValidPassword } from '@/pages/Signup/signupRules';
import type { AuthProvider } from '@/types/api';

export const NAME_MAX_LENGTH = 50; // 백엔드 UpdateNameRequest·SignupRequest와 같음

export interface PasswordForm {
  current: string;
  next: string;
  confirm: string;
}

export const EMPTY_PASSWORD_FORM: PasswordForm = { current: '', next: '', confirm: '' };

// 화면에 보이는 로그인 방식 이름
export function providerLabel(provider: AuthProvider): string {
  return provider === 'GOOGLE' ? '구글' : '이메일';
}

// 이메일로 가입한 계정만 비밀번호가 있음 (구글 계정은 비밀번호 칸을 숨기고, 탈퇴도 확인 버튼만)
export function hasPassword(provider: AuthProvider): boolean {
  return provider === 'EMAIL';
}

// 이름 저장: 비우지 않았고, 50자 이하이고, 지금 이름과 다를 때만
export function canSaveName(currentName: string, draft: string): boolean {
  const name = draft.trim();
  return name !== '' && name.length <= NAME_MAX_LENGTH && name !== currentName;
}

// 새 비밀번호 확인 칸이 새 비밀번호와 다름 (확인 칸을 아직 안 썼으면 false — 쓰는 중에 빨간 글씨가 먼저 뜨지 않게)
export function isConfirmMismatch(form: PasswordForm): boolean {
  return form.confirm !== '' && form.confirm !== form.next;
}

export function canChangePassword(form: PasswordForm): boolean {
  return form.current !== '' && isValidPassword(form.next) && form.next === form.confirm;
}

// 탈퇴 확인 창의 '탈퇴' 버튼: 이메일 계정은 비밀번호를 넣어야, 구글 계정은 바로
export function canWithdraw(provider: AuthProvider, password: string): boolean {
  return !hasPassword(provider) || password !== '';
}
