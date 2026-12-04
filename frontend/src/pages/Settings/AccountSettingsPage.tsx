// pages/Settings/AccountSettingsPage.tsx — 계정 설정 (헤더 프로필 메뉴, QA 피드백 16번)
// 내 정보(이름 바꾸기 · 이메일 · 로그인 방식) · 비밀번호 바꾸기(이메일 계정만) · 회원 탈퇴
import { useState, type FormEvent } from 'react';
import { changePassword, updateMe } from '@/api/auth';
import { Card, PageHero, Toast } from '@/components';
import { useCurrentUser, type CurrentUser } from '@/hooks/useCurrentUser';
import { useToast } from '@/hooks/useToast';
import { updateSessionUser } from '@/lib/session';
import { isValidPassword } from '@/pages/Signup/signupRules';
import {
  canChangePassword,
  canSaveName,
  EMPTY_PASSWORD_FORM,
  hasPassword,
  isConfirmMismatch,
  NAME_MAX_LENGTH,
  providerLabel,
  type PasswordForm,
} from './accountRules';
import { accountFailureMessage as failureMessage } from './accountErrors';
import { WithdrawDialog } from './components/WithdrawDialog';
import styles from './SettingsPage.module.css';

export function AccountSettingsPage() {
  const user = useCurrentUser();
  if (user === null) return null; // RequireAuth가 로그인 화면으로 보냄
  return <AccountSettings user={user} />;
}

export function AccountSettings({ user }: { user: CurrentUser }) {
  const { toast, showToast } = useToast();
  const [isWithdrawing, setIsWithdrawing] = useState(false); // 탈퇴 확인 창이 열려 있는지

  return (
    <PageHero title="계정 설정" centered>
      <div className={styles.column}>
        <ProfileSection user={user} onSaved={() => showToast('이름을 바꿨어요')} />
        {hasPassword(user.provider) && (
          <PasswordSection onChanged={() => showToast('비밀번호를 바꿨어요')} />
        )}
        <Card
          title="회원 탈퇴"
          actions={
            <button type="button" className={styles.danger} onClick={() => setIsWithdrawing(true)}>
              탈퇴하기
            </button>
          }
        >
          {null}
        </Card>
      </div>
      {isWithdrawing && <WithdrawDialog user={user} onClose={() => setIsWithdrawing(false)} />}
      {toast !== null && <Toast message={toast} />}
    </PageHero>
  );
}

function ProfileSection({ user, onSaved }: { user: CurrentUser; onSaved: () => void }) {
  const [name, setName] = useState(user.name);
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSaving || !canSaveName(user.name, name)) return;
    setIsSaving(true);
    setError(null);
    try {
      const updated = await updateMe({ name: name.trim() });
      updateSessionUser(updated);
      setName(updated.name);
      onSaved();
    } catch (caught) {
      setError(failureMessage(caught));
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Card title="내 정보">
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        <div className={styles.field}>
          <label className={styles.label} htmlFor="account-name">
            이름
          </label>
          <div className={styles.inline}>
            <input
              id="account-name"
              className={styles.input}
              type="text"
              autoComplete="name"
              maxLength={NAME_MAX_LENGTH}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <button
              className={styles.submit}
              type="submit"
              disabled={isSaving || !canSaveName(user.name, name)}
            >
              {isSaving ? '저장하는 중…' : '저장'}
            </button>
          </div>
        </div>
        {error !== null && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
      </form>
      <dl className={styles.facts}>
        <div className={styles.fact}>
          <dt className={styles.label}>이메일</dt>
          <dd className={styles.value}>{user.email}</dd>
        </div>
        <div className={styles.fact}>
          <dt className={styles.label}>로그인 방식</dt>
          <dd className={styles.value}>{providerLabel(user.provider)}</dd>
        </div>
      </dl>
    </Card>
  );
}

function PasswordSection({ onChanged }: { onChanged: () => void }) {
  const [form, setForm] = useState<PasswordForm>(EMPTY_PASSWORD_FORM);
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  function update(key: keyof PasswordForm, value: string) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSaving || !canChangePassword(form)) return;
    setIsSaving(true);
    setError(null);
    try {
      await changePassword({ currentPassword: form.current, newPassword: form.next });
      setForm(EMPTY_PASSWORD_FORM);
      onChanged();
    } catch (caught) {
      setError(failureMessage(caught));
    } finally {
      setIsSaving(false);
    }
  }

  const newPasswordInvalid = form.next !== '' && !isValidPassword(form.next);

  return (
    <Card title="비밀번호 바꾸기">
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        <label className={styles.field}>
          <span className={styles.label}>지금 비밀번호</span>
          <input
            className={styles.input}
            type="password"
            autoComplete="current-password"
            value={form.current}
            onChange={(event) => update('current', event.target.value)}
          />
        </label>
        <label className={styles.field}>
          <span className={styles.label}>새 비밀번호</span>
          <input
            className={styles.input}
            type="password"
            autoComplete="new-password"
            placeholder="8자 이상, 영문과 숫자를 섞어 주세요"
            aria-invalid={newPasswordInvalid}
            value={form.next}
            onChange={(event) => update('next', event.target.value)}
          />
        </label>
        <label className={styles.field}>
          <span className={styles.label}>새 비밀번호 확인</span>
          <input
            className={styles.input}
            type="password"
            autoComplete="new-password"
            aria-invalid={isConfirmMismatch(form)}
            value={form.confirm}
            onChange={(event) => update('confirm', event.target.value)}
          />
        </label>
        {isConfirmMismatch(form) && <p className={styles.error}>새 비밀번호가 서로 달라요</p>}
        {error !== null && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
        <div className={styles.actions}>
          <button
            className={styles.submit}
            type="submit"
            disabled={isSaving || !canChangePassword(form)}
          >
            {isSaving ? '바꾸는 중…' : '비밀번호 바꾸기'}
          </button>
        </div>
      </form>
    </Card>
  );
}
