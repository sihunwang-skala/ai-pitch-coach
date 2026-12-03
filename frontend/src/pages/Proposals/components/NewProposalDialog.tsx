// src/pages/Proposals/components/NewProposalDialog.tsx — 새 제안 만들기 창. editing을 넘기면 같은 창이 '제안 정보 수정'으로 열림 (피그마 v4)
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import { useCreateProposalMutation, useUpdateProposalMutation } from '@/queries/proposals';
import { STRATEGY_META, strategyOptions } from '@/constants/presentationStrategy';
import type {
  PresentationStrategy,
  ProposalCreateRequest,
  ProposalDetailResponse,
} from '@/types/api';
import { countDaysUntil, formatDday } from '@/utils/date';
import { DeleteProposalDialog } from './DeleteProposalDialog';
import styles from './NewProposalDialog.module.css';

interface NewProposalDialogProps {
  onClose: () => void;
  editing?: ProposalDetailResponse; // 있으면 이 제안을 고치는 창, 없으면 새로 만드는 창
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
  strategy: PresentationStrategy | ''; // 제안 전략. 안 골랐으면 ''
}

const INITIAL_FORM: FormState = {
  title: '',
  clientName: '',
  presentationDate: '',
  proposalDueDate: '',
  presentationMinutes: 20,
  qaMinutes: 10,
  strategy: '',
};

// 고칠 제안의 값 → 입력 칸 (없는 값은 새 제안의 처음 값)
function toForm(detail: ProposalDetailResponse): FormState {
  return {
    title: detail.title,
    clientName: detail.clientName ?? '',
    presentationDate: detail.presentationDate ?? '',
    proposalDueDate: detail.proposalDueDate ?? '',
    qaMinutes: detail.qaMinutes ?? INITIAL_FORM.qaMinutes,
    presentationMinutes: detail.presentationMinutes ?? INITIAL_FORM.presentationMinutes,
    strategy: detail.presentationStrategy ?? '',
  };
}

// 선택지에 없는 예전 값(예: 15분)도 고를 수 있게 끼워 넣음
function withCurrent(options: number[], current: number): number[] {
  return options.includes(current) ? options : [...options, current].sort((a, b) => a - b);
}

// 입력값 → 백엔드 요청 모양 (빈 칸은 null)
function toRequest(form: FormState): ProposalCreateRequest {
  return {
    title: form.title.trim(),
    clientName: form.clientName.trim() || null,
    presentationDate: form.presentationDate || null,
    proposalDueDate: form.proposalDueDate || null,
    presentationMinutes: form.presentationMinutes,
    qaMinutes: form.qaMinutes,
    presentationStrategy: form.strategy === '' ? null : form.strategy,
  };
}

export function NewProposalDialog({ onClose, editing }: NewProposalDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const isEditing = editing !== undefined;
  // 창을 열었을 때의 값 — 바뀐 내용이 있는지 견주는 기준
  const [initialForm] = useState<FormState>(() => (editing ? toForm(editing) : INITIAL_FORM));
  const [form, setForm] = useState<FormState>(initialForm);
  const [isDeleting, setIsDeleting] = useState(false); // 삭제 확인 창이 열려 있는지
  const createMutation = useCreateProposalMutation();
  const updateMutation = useUpdateProposalMutation(editing?.id ?? 0); // 수정일 때만 씀
  const { isPending, isError, error } = isEditing ? updateMutation : createMutation;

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
    form.title !== initialForm.title ||
    form.clientName !== initialForm.clientName ||
    form.presentationDate !== initialForm.presentationDate ||
    form.proposalDueDate !== initialForm.proposalDueDate ||
    form.presentationMinutes !== initialForm.presentationMinutes ||
    form.qaMinutes !== initialForm.qaMinutes ||
    form.strategy !== initialForm.strategy;

  function change<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!canSubmit) return;
    if (isEditing) {
      updateMutation.mutate(toRequest(form), { onSuccess: onClose });
      return;
    }
    // 만들면 그 제안의 홈으로 이동
    createMutation.mutate(toRequest(form), {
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
            {isEditing ? '제안 정보 수정' : '새 제안 만들기'}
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
              {withCurrent(PRESENTATION_MINUTES, form.presentationMinutes).map((minutes) => (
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
              {withCurrent(QA_MINUTES, form.qaMinutes).map((minutes) => (
                <option key={minutes} value={minutes}>
                  질의응답 {minutes}분
                </option>
              ))}
            </select>
          </label>
        </div>

        <label className={styles.field}>
          <span className={styles.label}>제안 전략</span>
          <select
            className={styles.input}
            value={form.strategy}
            onChange={(event) =>
              change('strategy', event.target.value as PresentationStrategy | '')
            }
          >
            <option value="">전략을 골라 주세요 (선택)</option>
            {strategyOptions(initialForm.strategy).map((strategy) => (
              <option key={strategy} value={strategy}>
                {STRATEGY_META[strategy].label} ({STRATEGY_META[strategy].examples})
              </option>
            ))}
          </select>
          <span className={styles.fieldHint}>
            전략마다 꼭 올려야 하는 자료가 달라요. 설득형은 제안서·RFP·PPT·발표 대본, 청중 참여형은
            PPT·발표 대본이에요.
          </span>
        </label>

        <p className={styles.help}>
          발표 날짜는 메인의 D-day와 ‘내 제안’ 정렬에 써요. 나중에 바꿀 수 있어요.
        </p>

        {isError && (
          <p className={styles.error} role="alert">
            {error.message}
          </p>
        )}

        <footer className={styles.footer}>
          {isEditing && (
            <button type="button" className={styles.delete} onClick={() => setIsDeleting(true)}>
              이 제안 삭제
            </button>
          )}
          <button type="button" className={styles.cancel} onClick={handleClose}>
            취소
          </button>
          <button type="submit" className={styles.submit} disabled={!canSubmit}>
            {isEditing
              ? isPending
                ? '저장하는 중…'
                : '저장하기'
              : isPending
                ? '만드는 중…'
                : '만들고 시작하기'}
          </button>
        </footer>
      </form>

      {isEditing && isDeleting && (
        <DeleteProposalDialog
          proposalId={editing.id}
          title={editing.title}
          onClose={() => setIsDeleting(false)}
        />
      )}
    </dialog>
  );
}
