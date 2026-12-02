// pages/Login/loginMessages.ts — 로그인 화면의 실패 문구 (화면과 테스트가 같이 씀)
export const WRONG_MESSAGE = '이메일 또는 비밀번호가 맞지 않아요';

// 서버는 간편 로그인 실패 이유를 알려 주지 않고 모두 /login?error=oauth로 보내서(이메일 제공 미동의, 이메일로 가입한 주소 등) 흔한 경우를 같이 적음
export const SOCIAL_ERROR_MESSAGE =
  '간편 로그인을 하지 못했어요. 이메일 제공에 동의하지 않았거나 이메일로 이미 가입한 주소면 실패할 수 있어요';

// 주소의 ?error= 값으로 처음 보여 줄 문구를 정함
export function initialLoginError(errorParam: string | null): string | null {
  return errorParam === 'oauth' ? SOCIAL_ERROR_MESSAGE : null;
}
