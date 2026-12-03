// pages/Qa/components/QaEndConfirmDialog.tsx — '연습 끝내기'를 눌렀을 때 정말 끝낼지 묻는 창 (12/3 테스트 피드백)
// 잘못 눌러 연습이 끝나지 않게 한 번 더 물음. 모양은 연습을 끝냈을 때 창(QaDoneDialog)과 같음
import { useEffect, useRef } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import styles from './QaDoneDialog.module.css';

interface QaEndConfirmDialogProps {
  onConfirm: () => void; // 끝내기
  onCancel: () => void; // 취소 (Esc 포함)
}

export function QaEndConfirmDialog({ onConfirm, onCancel }: QaEndConfirmDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="qa-end-title"
      onClose={onCancel}
    >
      <h2 id="qa-end-title" className={styles.title}>
        정말 끝낼까요?
      </h2>
      <div className={shared.actions}>
        <button type="button" className={shared.primary} onClick={onConfirm}>
          끝내기
        </button>
        {/* 처음 포커스는 취소에 — 엔터를 눌러도 바로 끝나지 않게 */}
        <button type="button" className={shared.outline} onClick={onCancel} autoFocus>
          취소
        </button>
      </div>
    </dialog>
  );
}
