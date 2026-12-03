// pages/Qa/components/QaEndConfirmDialog.tsx — '연습 끝내기'를 눌렀을 때 정말 끝낼지 묻는 창 (12/3 테스트 피드백)
// 잘못 눌러 연습이 끝나지 않게 한 번 더 물음. 모양은 다른 확인 창(제안 삭제·발표 자료 바꾸기)과 같음
import { useEffect, useRef } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import styles from './QaEndConfirmDialog.module.css';

interface QaEndConfirmDialogProps {
  onConfirm: () => void; // 끝내기
  onCancel: () => void; // 취소 (Esc 포함)
}

export function QaEndConfirmDialog({ onConfirm, onCancel }: QaEndConfirmDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);

  // 창을 연 뒤에 취소에 포커스 — React의 autoFocus는 창이 아직 닫혀 있을 때(showModal 전) focus()를 불러 무시되고,
  // showModal()이 창 안 첫 버튼(끝내기)에 포커스를 줘서 엔터·스페이스만 눌러도 끝났음 (#318 승민 님)
  useEffect(() => {
    dialogRef.current?.showModal();
    cancelRef.current?.focus();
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
      {/* 버튼 순서는 다른 확인 창처럼 [취소][끝내기], 오른쪽 정렬 */}
      <footer className={styles.footer}>
        {/* 처음 포커스는 취소에 — 엔터·스페이스를 눌러도 바로 끝나지 않게 (위 useEffect에서) */}
        <button ref={cancelRef} type="button" className={shared.outline} onClick={onCancel}>
          취소
        </button>
        <button type="button" className={shared.primary} onClick={onConfirm}>
          끝내기
        </button>
      </footer>
    </dialog>
  );
}
