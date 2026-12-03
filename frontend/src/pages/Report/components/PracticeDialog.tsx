// pages/Report/components/PracticeDialog.tsx — '이 문장 다시 말하기' 창 (작업 명세 C6·F5)
// 리포트의 카드·메시지 목록이 같은 messageId로 이 창을 엶 (W-F2)
// 녹음·업로드·결과 비교는 W-F4에서 이 창 안에 채움 — 지금은 고른 메시지와 범위 안내만
import { useEffect, useRef } from 'react';
import styles from './PracticeDialog.module.css';

interface PracticeDialogProps {
  messageId: string;
  messageText: string | null;
  onClose: () => void;
}

export function PracticeDialog({ messageId, messageText, onClose }: PracticeDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="practice-dialog-title"
      onClose={onClose}
    >
      <header className={styles.header}>
        <h2 id="practice-dialog-title" className={styles.title}>
          이 문장 다시 말하기
        </h2>
        <button type="button" className={styles.close} onClick={onClose}>
          닫기
        </button>
      </header>
      <p className={styles.message}>
        <span className={styles.messageId}>{messageId}</span>
        {messageText ?? '메시지 글을 찾지 못했어요'}
      </p>
      <p className={styles.note}>음성만 녹음해 손짓·시선은 확인하지 않아요</p>
    </dialog>
  );
}
