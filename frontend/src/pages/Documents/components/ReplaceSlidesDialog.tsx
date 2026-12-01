// pages/Documents/components/ReplaceSlidesDialog.tsx — 발표 자료 바꾸기 확인 창 (피그마 '자료 올리기 — 발표 자료 바꾸기 확인 창')
// 발표 자료의 ✕를 누르면 뜸: 지우면 써 둔 스크립트도 지워지고, 새 자료를 올리면 서버가 스크립트를 다시 만듦
import { useEffect, useRef } from 'react';
import { CloseIcon } from './icons';
import styles from './ReplaceSlidesDialog.module.css';

interface ReplaceSlidesDialogProps {
  fileName: string; // 안내 문구에 넣을 파일 이름
  onConfirm: () => void; // '바꾸기' — 발표 자료를 지움
  onClose: () => void;
}

export function ReplaceSlidesDialog({ fileName, onConfirm, onClose }: ReplaceSlidesDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="replace-slides-title"
      onClose={onClose} // Esc로 닫아도 부모의 상태를 같이 닫음
    >
      <h2 id="replace-slides-title" className={styles.title}>
        발표 자료를 바꿀까요?
      </h2>
      <p className={styles.text}>
        ‘{fileName}’를 지우면 써 둔 발표 스크립트도 함께 지워져요. 새 발표 자료를 올리면 스크립트를
        다시 만들어요.
      </p>
      <footer className={styles.footer}>
        <button type="button" className={styles.cancel} onClick={onClose}>
          취소
        </button>
        <button type="button" className={styles.confirm} onClick={onConfirm}>
          바꾸기
        </button>
      </footer>
      <button type="button" className={styles.close} aria-label="닫기" onClick={onClose}>
        <CloseIcon />
      </button>
    </dialog>
  );
}
