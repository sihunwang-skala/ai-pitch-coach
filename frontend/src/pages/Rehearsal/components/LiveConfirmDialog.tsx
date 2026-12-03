// pages/Rehearsal/components/LiveConfirmDialog.tsx — 실시간 발표에서 녹화를 버리기 전에 한 번 묻는 창
// (다시 찍기 · 녹화 중에 다른 화면으로 나가기). 모양은 질의응답 '정말 끝낼까요?' 창(QaEndConfirmDialog)과 같음
import { useEffect, useId, useRef } from 'react';
import dialogStyles from '@/pages/Qa/components/QaDoneDialog.module.css';
import shared from '../shared.module.css';

interface LiveConfirmDialogProps {
  title: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void; // 취소 (Esc 포함)
}

export function LiveConfirmDialog({
  title,
  confirmLabel,
  onConfirm,
  onCancel,
}: LiveConfirmDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();

  // 창을 연 뒤에 취소에 포커스 — 엔터·스페이스(발표용 리모컨 포함)만 눌러도 녹화가 버려지지 않게
  useEffect(() => {
    dialogRef.current?.showModal();
    cancelRef.current?.focus();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={dialogStyles.dialog}
      aria-labelledby={titleId}
      onClose={onCancel}
    >
      <h2 id={titleId} className={dialogStyles.title}>
        {title}
      </h2>
      <div className={shared.actions}>
        <button ref={cancelRef} type="button" className={shared.outline} onClick={onCancel}>
          취소
        </button>
        <button type="button" className={shared.primary} onClick={onConfirm}>
          {confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
