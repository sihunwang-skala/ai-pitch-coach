// src/pages/Proposals/components/NewProposalDialog.tsx — 새 제안 만들기 창 (피그마 v4 '새 제안 만들기')
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import { useCreateProposalMutation } from '@/queries/proposals';
import type { ProposalCreateRequest } from '@/types/api';
import { countDaysUntil, formatDday } from '@/utils/date';
import styles from './NewProposalDialog.module.css';

interface NewProposalDialogProps {
  onClose: () => void;
}

// 발표 형식 선택지 (분)
const PRESENTATION_MINUTES = [5, 10, 20, 30];
const QA_MINUTES = [10, 20, 30];
const TITLE_MAX_LENGTH = 255; // 백엔드 제한과 같게

interface FormState {
  title: string;
  clientName: string;
  presentationDate: string; // 'YYYY-MM-DD', 비어 있으면 ''
  proposalDueDate: string;
  presentationMinutes: number;
  qaMinutes: number;
}

const INITIAL_FORM: FormState = {
  title: '',
  clientName: '',
  presentationDate: '',
  proposalDueDate: '',
  presentationMinutes: 20,
  qaMinutes: 10,
};

// 입력값 → 백엔드 요청 모양 (빈 칸은 null)
function toRequest(form: FormState): ProposalCreateRequest {
  return {
    title: form.title.trim(),
    clientName: form.clientName.trim() || null,
    presentationDate: form.presentationDate || null,
    proposalDueDate: form.proposalDueDate || null,
    presentationMinutes: form.presentationMinutes,
    qaMinutes: form.qaMinutes,
  };
}

export function NewProposalDialog({ onClose }: NewProposalDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const [form, setForm] = useState<FormState>(INITIAL_FORM);
  const { mutate, isPending, isError, error } = useCreateProposalMutation();

  // 화면에 나타날 때 창을 엶. showModal()이라서 Esc로 닫히고 포커스가 창 안에 머묾
  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  const canSubmit = form.title.trim() !== '' && form.presentationDate !== '' && !isPending;
  const isDueAfterPresentation =
    form.proposalDueDate !== '' &&
    form.presentationDate !== '' &&
    form.proposalDueDate > form.presentationDate;
  const isDirty =
    form.title !== INITIAL_FORM.title ||
    form.clientName !== INITIAL_FORM.clientName ||
    form.presentationDate !== INITIAL_FORM.presentationDate ||
    form.proposalDueDate !== INITIAL_FORM.proposalDueDate ||
    form.presentationMinutes !== INITIAL_FORM.presentationMinutes ||
    form.qaMinutes !== INITIAL_FORM.qaMinutes;

  function change<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!canSubmit) return;
    // 만들면 그 제안의 홈으로 이동
    mutate(toRequest(form), {
      onSuccess: ({ id }) => navigate(paths.home(id)),
    });
  }

  function handleClose() {
    if (!isDirty || window.confirm('입력한 내용이 지워져요, 닫을까요?')) {
      onClose();
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="new-proposal-title"
      onClose={onClose}
      onCancel={(event) => {
        // Esc로 바로 닫히는 것을 막고, 입력한 내용이 있으면 물어봄
        event.preventDefault();
        handleClose();
      }}
    >
      <form className={styles.form} onSubmit={handleSubmit}>
        <header className={styles.header}>
          <h2 id="new-proposal-title" className={styles.title}>
            새 제안 만들기
          </h2>
          <button type="button" className={styles.close} aria-label="닫기" onClick={handleClose}>
            ×
          </button>
        </header>

        <label className={styles.field}>
          <span className={styles.label}>
            제안 이름 <strong className={styles.required}>필수</strong>
          </span>
          <input
            className={styles.input}
            type="text"
            placeholder="예: 2026 하반기 신사업 제안"
            maxLength={TITLE_MAX_LENGTH}
            required
            autoFocus
            value={form.title}
            onChange={(event) => change('title', event.target.value)}
          />
        </label>

        <label className={styles.field}>
          <span className={styles.label}>발주처</span>
          <input
            className={styles.input}
            type="text"
            placeholder="예: SKT"
            value={form.clientName}
            onChange={(event) => change('clientName', event.target.value)}
          />
        </label>

        <div className={styles.row}>
          <label className={styles.field}>
            <span className={styles.label}>
              제안 발표 날짜 <strong className={styles.required}>필수</strong>
            </span>
            <span className={styles.dateBox}>
              <input
                className={styles.dateInput}
                type="date"
                required
                value={form.presentationDate}
                onChange={(event) => change('presentationDate', event.target.value)}
              />
              {form.presentationDate !== '' && (
                <span className={styles.dday}>
                  {formatDday(countDaysUntil(form.presentationDate))}
                </span>
              )}
            </span>
          </label>

          <label className={styles.field}>
            <span className={styles.label}>제안서 마감 (선택)</span>
            <input
              className={styles.input}
              type="date"
              value={form.proposalDueDate}
              onChange={(event) => change('proposalDueDate', event.target.value)}
            />
          </label>
        </div>

        {isDueAfterPresentation && (
          <p className={styles.error}>제안서 마감이 발표 날짜보다 늦어요. 날짜를 확인해주세요.</p>
        )}

        <div className={styles.row}>
          <label className={styles.field}>
            <span className={styles.label}>발표 시간</span>
            <select
              className={styles.input}
              value={form.presentationMinutes}
              onChange={(event) => change('presentationMinutes', Number(event.target.value))}
            >
              {PRESENTATION_MINUTES.map((minutes) => (
                <option key={minutes} value={minutes}>
                  발표 {minutes}분
                </option>
              ))}
            </select>
          </label>

          <label className={styles.field}>
            <span className={styles.label}>질의응답 시간</span>
            <select
              className={styles.input}
              value={form.qaMinutes}
              onChange={(event) => change('qaMinutes', Number(event.target.value))}
            >
              {QA_MINUTES.map((minutes) => (
                <option key={minutes} value={minutes}>
                  질의응답 {minutes}분
                </option>
              ))}
            </select>
          </label>
        </div>

        <p className={styles.help}>
          발표 날짜는 메인의 D-day와 ‘내 제안’ 정렬에 써요. 나중에 바꿀 수 있어요.
        </p>

        {isError && (
          <p className={styles.error} role="alert">
            {error.message}
          </p>
        )}

        <footer className={styles.footer}>
          <button type="button" className={styles.cancel} onClick={handleClose}>
            취소
          </button>
          <button type="submit" className={styles.submit} disabled={!canSubmit}>
            {isPending ? '만드는 중…' : '만들고 시작하기'}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
