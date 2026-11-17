// pages/Login/LoginPage.tsx — 로그인 (미리 넣어 둔 계정 5개만). 성공하면 내 제안으로 감
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { signIn } from '@/lib/session';
import { MOCK_ACCOUNTS } from '@/mocks/user';
import { paths } from '@/paths';
import styles from './LoginPage.module.css';

const ERROR_MESSAGE = '이메일 또는 비밀번호가 맞지 않아요';

export function LoginPage() {
  const user = useCurrentUser();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [hasError, setHasError] = useState(false);

  // 이미 로그인했으면 내 제안으로
  if (user !== null) return <Navigate to={paths.proposals()} replace />;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (signIn(email, password)) {
      navigate(paths.proposals(), { replace: true });
      return;
    }
    setHasError(true);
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

        {hasError && (
          <p className={styles.error} role="alert">
            {ERROR_MESSAGE}
          </p>
        )}

        <button className={styles.submit} type="submit">
          로그인
        </button>

        <p className={styles.foot}>
          계정이 없나요?{' '}
          <Link className={styles.footLink} to={paths.signup()}>
            회원가입
          </Link>
        </p>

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
                  setHasError(false);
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
