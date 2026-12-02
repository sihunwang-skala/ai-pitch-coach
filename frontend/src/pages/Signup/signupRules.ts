// pages/Signup/signupRules.ts — 회원가입 칸을 다 채웠는지 (다 맞아야 '가입하고 시작하기'를 누를 수 있음)
export interface SignupForm {
  name: string;
  email: string;
  password: string;
  agreed: boolean;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const PASSWORD_MIN_LENGTH = 8;

// 피그마 안내대로 8자 이상, 영문과 숫자를 섞음
export function isValidPassword(password: string): boolean {
  return password.length >= PASSWORD_MIN_LENGTH && /[A-Za-z]/.test(password) && /\d/.test(password);
}

export function isValidEmail(email: string): boolean {
  return EMAIL_PATTERN.test(email.trim());
}

export function canSubmitSignup(form: SignupForm): boolean {
  return (
    form.name.trim() !== '' &&
    isValidEmail(form.email) &&
    isValidPassword(form.password) &&
    form.agreed
  );
}
