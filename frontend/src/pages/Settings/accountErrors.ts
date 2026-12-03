// pages/Settings/accountErrors.ts — 계정 설정 요청이 실패했을 때 보일 글
import { ApiError, FALLBACK_MESSAGE } from '@/api/client';
import { forgetSession } from '@/lib/session';

// 401이면 서버 로그인이 이미 끝난 것(계정이 없어짐·쿠키 만료) → 이 브라우저의 로그인도 지움 (RequireAuth가 로그인 화면으로 보냄)
// /api/auth/*의 401은 api/client가 로그인을 지우지 않아서 여기서 지움
export function accountFailureMessage(caught: unknown): string {
  if (caught instanceof ApiError) {
    if (caught.status === 401) forgetSession();
    return caught.message;
  }
  return FALLBACK_MESSAGE;
}
