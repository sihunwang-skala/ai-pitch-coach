// pages/Settings/components/WithdrawDialog.tsx — 회원 탈퇴 확인 창 (모양은 제안 삭제 확인 창과 같게)
// 이메일 계정은 비밀번호를 다시 넣어야 '탈퇴'를 누를 수 있고, 구글 계정은 '탈퇴' 버튼만
// 탈퇴하면 서버가 쿠키를 지움 → 이 브라우저의 로그인·알림 설정도 지우고 랜딩으로
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { withdraw } from '@/api/auth';
import type { CurrentUser } from '@/hooks/useCurrentUser';
import { clearNotificationSettings } from '@/lib/notificationSettings';
import { forgetSession } from '@/lib/session';
import { paths } from '@/paths';
import { accountFailureMessage } from '../accountErrors';
import { canWithdraw, hasPassword } from '../accountRules';
import styles from './WithdrawDialog.module.css';

interface WithdrawDialogProps {
  user: CurrentUser;
  onClose: () => void;
}

export function WithdrawDialog({ user, onClose }: WithdrawDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isPending, setIsPending] = useState(false);
  const needsPassword = hasPassword(user.provider);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isPending || !canWithdraw(user.provider, password)) return;
    setIsPending(true);
    setError(null);
    try {
      await withdraw(needsPassword ? { password } : {});
      clearNotificationSettings(user.userId);
      // 로그인을 지우면 RequireAuth가 로그인 화면 대신 랜딩으로 보냄
      forgetSession(paths.landing());
    } catch (caught) {
      setError(accountFailureMessage(caught));
      setIsPending(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="withdraw-title"
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} noValidate>
        <header className={styles.header}>
          <h2 id="withdraw-title" className={styles.title}>
            탈퇴할까요?
          </h2>
          <button type="button" className={styles.close} onClick={onClose}>
            닫기
          </button>
        </header>

        <p className={styles.text}>
          만든 제안과 스크립트, 올린 자료, 리허설 영상, 리포트가 모두 지워져요. 탈퇴한 뒤에는 되돌릴
          수 없어요.
        </p>

        {needsPassword && (
          <label className={styles.field}>
            <span className={styles.label}>비밀번호</span>
            <input
              className={styles.input}
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
        )}

        {error !== null && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        <footer className={styles.footer}>
          <button type="button" className={styles.cancel} onClick={onClose}>
            취소
          </button>
          <button
            type="submit"
            className={styles.confirm}
            disabled={isPending || !canWithdraw(user.provider, password)}
          >
            {isPending ? '탈퇴하는 중…' : '탈퇴'}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
