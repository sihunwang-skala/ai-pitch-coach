// pages/Login/LoginPage.tsx — 로그인. 이메일·비밀번호(계정 5개 또는 이메일로 가입한 계정) + 간편 로그인(구글·카카오·네이버)
// 성공하면 내 제안으로 감. 간편 로그인이 실패하면 서버가 /login?error=oauth로 돌려보냄
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router';
import { ApiError, FALLBACK_MESSAGE } from '@/api/client';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { signIn } from '@/lib/session';
import { MOCK_ACCOUNTS } from '@/mocks/user';
import { paths, SIGNUP_ENABLED } from '@/paths';
import { initialLoginError, WRONG_MESSAGE } from './loginMessages';
import { SocialButtons } from './SocialButtons';
import styles from './LoginPage.module.css';

export function LoginPage() {
  const user = useCurrentUser();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(() =>
    initialLoginError(searchParams.get('error')),
  );
  const [isSubmitting, setIsSubmitting] = useState(false);

  // 이미 로그인했으면 내 제안으로
  if (user !== null) return <Navigate to={paths.proposals()} replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;
    setIsSubmitting(true);
    try {
      const result = await signIn(email, password);
      if (result === 'ok') {
        navigate(paths.proposals(), { replace: true });
        return;
      }
      setError(WRONG_MESSAGE);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : FALLBACK_MESSAGE);
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.intro}>
        <h1 className={styles.heading}>다시 오셨네요</h1>
        <p className={styles.lead}>이어서 발표를 준비해 보세요.</p>
      </div>

      <form className={styles.card} onSubmit={handleSubmit} noValidate>
        <h2 className={styles.title}>로그인</h2>

        <label className={styles.field}>
          <span className={styles.label}>이메일</span>
          <input
            className={styles.input}
            type="email"
            autoComplete="username"
            placeholder="name@company.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span className={styles.label}>비밀번호</span>
          <input
            className={styles.input}
            type="password"
            autoComplete="current-password"
            placeholder="비밀번호"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>

        {error !== null && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        <button className={styles.submit} type="submit" disabled={isSubmitting}>
          로그인
        </button>

        <SocialButtons action="로그인" />

        {SIGNUP_ENABLED && (
          <p className={styles.foot}>
            계정이 없나요?{' '}
            <Link className={styles.footLink} to={paths.signup()}>
              회원가입
            </Link>
          </p>
        )}

        {/* 개발 서버에서만: 계정을 누르면 이메일 칸에 채워 줌 */}
        {import.meta.env.DEV && (
          <div className={styles.accounts}>
            <p className={styles.accountsTitle}>테스트 계정 (개발 서버에서만 보여요)</p>
            {MOCK_ACCOUNTS.map((account) => (
              <button
                key={account.email}
                type="button"
                className={styles.account}
                onClick={() => {
                  setEmail(account.email);
                  setError(null);
                }}
              >
                {account.name} · {account.email}
              </button>
            ))}
          </div>
        )}
      </form>
    </div>
  );
}
