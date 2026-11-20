// src/pages/Proposals/components/DeleteProposalDialog.tsx — 제안 삭제 확인 창 (피그마 v4 '제안 삭제 확인 창')
import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import { useDeleteProposalMutation } from '@/queries/proposals';
import styles from './DeleteProposalDialog.module.css';

interface DeleteProposalDialogProps {
  proposalId: number;
  title: string; // 안내 문구에 넣을 제안 이름
  onClose: () => void;
}

export function DeleteProposalDialog({ proposalId, title, onClose }: DeleteProposalDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const { mutate, isPending, isError, error } = useDeleteProposalMutation();

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  function handleDelete() {
    mutate(proposalId, { onSuccess: () => navigate(paths.proposals()) });
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="delete-proposal-title"
      // 이 창은 수정 창(<dialog>) 안에 그려져서, 막지 않으면 React가 cancel·close를 바깥 창에도 전함
      // → Esc를 눌렀을 때 바깥 창의 "입력한 내용이 지워져요" 확인이 뜨거나 수정 창까지 닫힘
      onCancel={(event) => event.stopPropagation()}
      onClose={(event) => {
        event.stopPropagation();
        onClose();
      }}
    >
      <header className={styles.header}>
        <h2 id="delete-proposal-title" className={styles.title}>
          이 제안을 삭제할까요?
        </h2>
        <button type="button" className={styles.close} onClick={onClose}>
          닫기
        </button>
      </header>

      <p className={styles.text}>
        ‘{title}’의 스크립트, 올린 자료, 리허설 영상, 리포트가 모두 지워져요. 삭제한 뒤에는 되돌릴
        수 없어요.
      </p>

      {isError && (
        <p className={styles.error} role="alert">
          {error.message}
        </p>
      )}

      <footer className={styles.footer}>
        <button type="button" className={styles.cancel} onClick={onClose}>
          취소
        </button>
        <button type="button" className={styles.delete} disabled={isPending} onClick={handleDelete}>
          {isPending ? '삭제하는 중…' : '삭제'}
        </button>
      </footer>
    </dialog>
  );
}
