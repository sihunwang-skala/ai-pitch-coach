// pages/Signup/SignupPage.tsx — 회원가입 (피그마 '회원가입' 프레임: 이름·이메일·비밀번호·약관 동의)
// 아래 간편 가입(구글)은 그 서비스 인증을 받아 서버가 계정을 만듦. 성공하면 내 제안으로 감
// 화면 모양은 로그인과 같아서 로그인 스타일을 같이 씀
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';
import { ApiError, FALLBACK_MESSAGE } from '@/api/client';
import { signup } from '@/api/auth';
import { useCurrentUser } from '@/hooks/useCurrentUser';
import { saveServerSession } from '@/lib/session';
import { paths, SIGNUP_ENABLED } from '@/paths';
import styles from '@/pages/Login/LoginPage.module.css';
import { SocialButtons } from '@/pages/Login/SocialButtons';
import { canSubmitSignup, type SignupForm } from './signupRules';

const EMPTY_FORM: SignupForm = { name: '', email: '', password: '', agreed: false };

export function SignupPage() {
  const user = useCurrentUser();
  const navigate = useNavigate();
  const [form, setForm] = useState<SignupForm>(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // 회원가입을 닫아 둔 빌드면 로그인으로, 이미 로그인했으면 내 제안으로
  if (!SIGNUP_ENABLED) return <Navigate to={paths.login()} replace />;
  if (user !== null) return <Navigate to={paths.proposals()} replace />;

  if (import.meta.env.VITE_SIGNUP_ENABLED === 'google') {
    return (
      <div className={styles.page}>
        <section className={styles.card}>
          <h1 className={styles.title}>회원가입</h1>
          <SocialButtons action="가입하기" />
          <p className={styles.foot}>
            이미 계정이 있나요?{' '}
            <Link className={styles.footLink} to={paths.login()}>
              로그인
            </Link>
          </p>
        </section>
      </div>
    );
  }

  function update<K extends keyof SignupForm>(key: K, value: SignupForm[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting || !canSubmitSignup(form)) return;
    setIsSubmitting(true);
    setError(null);
    try {
      const created = await signup({
        name: form.name.trim(),
        email: form.email.trim(),
        password: form.password,
        agreedToTerms: form.agreed,
      });
      saveServerSession(created);
      navigate(paths.proposals(), { replace: true });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : FALLBACK_MESSAGE);
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.intro}>
        <h1 className={styles.heading}>무료로 시작하기</h1>
        <p className={styles.lead}>첫 분석 2회는 무료예요. 카드 정보는 받지 않아요.</p>
      </div>

      <form className={styles.card} onSubmit={handleSubmit} noValidate>
        <h2 className={styles.title}>회원가입</h2>

        <label className={styles.field}>
          <span className={styles.label}>이름</span>
          <input
            className={styles.input}
            type="text"
            autoComplete="name"
            placeholder="홍길동"
            value={form.name}
            onChange={(event) => update('name', event.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span className={styles.label}>이메일</span>
          <input
            className={styles.input}
            type="email"
            autoComplete="email"
            placeholder="name@company.com"
            value={form.email}
            onChange={(event) => update('email', event.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span className={styles.label}>비밀번호</span>
          <input
            className={styles.input}
            type="password"
            autoComplete="new-password"
            placeholder="8자 이상, 영문과 숫자를 섞어 주세요"
            value={form.password}
            onChange={(event) => update('password', event.target.value)}
          />
        </label>

        <label className={styles.check}>
          <input
            className={styles.checkbox}
            type="checkbox"
            checked={form.agreed}
            onChange={(event) => update('agreed', event.target.checked)}
          />
          이용약관과 개인정보 처리방침에 동의해요
        </label>

        {error !== null && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        <button
          className={styles.submit}
          type="submit"
          disabled={isSubmitting || !canSubmitSignup(form)}
        >
          가입하고 시작하기
        </button>

        <SocialButtons action="가입하기" />

        <p className={styles.foot}>
          이미 계정이 있나요?{' '}
          <Link className={styles.footLink} to={paths.login()}>
            로그인
          </Link>
        </p>
      </form>
    </div>
  );
}
