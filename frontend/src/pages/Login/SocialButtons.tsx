// pages/Login/SocialButtons.tsx — 간편 로그인 버튼 (구글 · 카카오 · 네이버). 로그인·회원가입 화면이 같이 씀
// 누르면 서버의 간편 로그인 주소로 이동 → 처음 온 사람은 서버가 계정을 만들고(회원가입), 아니면 로그인
import { socialLoginUrl } from '@/api/auth';
import type { SocialProvider } from '@/types/api';
import styles from './SocialButtons.module.css';

interface SocialButtonsProps {
  action: '로그인' | '가입하기'; // 버튼 글자 끝 (구글로 로그인 / 구글로 가입하기)
}

const PROVIDERS: { provider: SocialProvider; label: string }[] = [
  { provider: 'google', label: '구글' },
  { provider: 'kakao', label: '카카오' },
  { provider: 'naver', label: '네이버' },
];

export function SocialButtons({ action }: SocialButtonsProps) {
  return (
    <div className={styles.wrap}>
      <p className={styles.divider}>
        <span>또는</span>
      </p>
      {PROVIDERS.map(({ provider, label }) => (
        <a
          key={provider}
          className={`${styles.button} ${styles[provider]}`}
          href={socialLoginUrl(provider)}
        >
          <ProviderIcon provider={provider} />
          {label}로 {action}
        </a>
      ))}
    </div>
  );
}

function ProviderIcon({ provider }: { provider: SocialProvider }) {
  if (provider === 'google') {
    return (
      <svg className={styles.icon} width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
        <path
          fill="#EA4335"
          d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
        />
        <path
          fill="#4285F4"
          d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
        />
        <path
          fill="#FBBC05"
          d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
        />
        <path
          fill="#34A853"
          d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
        />
      </svg>
    );
  }
  if (provider === 'kakao') {
    return (
      <svg className={styles.icon} width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
        <path
          fill="currentColor"
          d="M12 3C6.48 3 2 6.58 2 11c0 2.83 1.88 5.32 4.7 6.74l-.96 3.53c-.08.31.27.56.54.38l4.2-2.78c.5.06 1 .09 1.52.09 5.52 0 10-3.58 10-8S17.52 3 12 3z"
        />
      </svg>
    );
  }
  return (
    <svg className={styles.icon} width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
      <path fill="currentColor" d="M16.27 12.84 7.46 0H0v24h7.73V11.16L16.54 24H24V0h-7.73z" />
    </svg>
  );
}
