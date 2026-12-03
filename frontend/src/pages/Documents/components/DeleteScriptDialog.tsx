// pages/Documents/components/DeleteScriptDialog.tsx — 발표 대본 지우기 확인 창
// '발표 대본' 줄의 ✕를 누르면 뜸: 지우면 대본 기록과 모든 장의 스크립트 글이 비고 되돌릴 수 없어서 먼저 물어봄
// 모양은 발표 자료 바꾸기 확인 창(ReplaceSlidesDialog)과 같음
import { useEffect, useRef } from 'react';
import { CloseIcon } from './icons';
import styles from './ReplaceSlidesDialog.module.css';

interface DeleteScriptDialogProps {
  onConfirm: () => void; // '지우기'
  onClose: () => void;
}

export function DeleteScriptDialog({ onConfirm, onClose }: DeleteScriptDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="delete-script-title"
      onClose={onClose} // Esc로 닫아도 부모의 상태를 같이 닫음
    >
      <h2 id="delete-script-title" className={styles.title}>
        발표 대본을 지울까요?
      </h2>
      <p className={styles.text}>모든 장의 스크립트 글도 비워져요.</p>
      <footer className={styles.footer}>
        <button type="button" className={styles.cancel} onClick={onClose}>
          취소
        </button>
        <button type="button" className={styles.confirm} onClick={onConfirm}>
          지우기
        </button>
      </footer>
      <button type="button" className={styles.close} aria-label="닫기" onClick={onClose}>
        <CloseIcon />
      </button>
    </dialog>
  );
}
