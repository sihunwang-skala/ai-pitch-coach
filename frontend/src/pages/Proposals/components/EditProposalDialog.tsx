// src/pages/Proposals/components/EditProposalDialog.tsx — 제안 정보 수정 창. 제안 상세를 받아 온 뒤 새 제안 만들기 창을 값이 채워진 채로 엶
// 받는 동안에는 같은 크기의 창을 먼저 띄우고 입력 칸 자리를 회색으로 보여 줌 (눌러도 아무것도 안 뜨는 것처럼 보이지 않게)
import { useEffect, useRef } from 'react';
import { useProposalQuery } from '@/queries/proposals';
import skeleton from '@/styles/skeleton.module.css';
import { NewProposalDialog } from './NewProposalDialog';
import styles from './NewProposalDialog.module.css';

interface EditProposalDialogProps {
  proposalId: number;
  onClose: () => void;
}

export function EditProposalDialog({ proposalId, onClose }: EditProposalDialogProps) {
  const { data, isPending, isError } = useProposalQuery(proposalId);
  if (isPending) return <EditProposalSkeleton onClose={onClose} />;
  if (isError)
    return <p role="alert">제안 정보를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.</p>;
  // 창이 열려 있는 동안 상세를 다시 받아도 입력하던 값은 그대로 둠 (처음 값으로만 채움)
  return <NewProposalDialog editing={data} onClose={onClose} />;
}

// 받는 중: 창 제목과 ×는 그대로, 라벨 · 입력 칸 · 버튼 자리는 회색 막대 (칸 배치는 수정 창과 같음)
function EditProposalSkeleton({ onClose }: { onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  // 화면에 나타날 때 창을 엶 (수정 창과 같은 showModal → Esc로 닫힘)
  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="edit-proposal-loading-title"
      aria-busy="true"
      onClose={onClose}
    >
      <div className={styles.form}>
        <header className={styles.header}>
          <h2 id="edit-proposal-loading-title" className={styles.title}>
            제안 정보 수정
          </h2>
          <button type="button" className={styles.close} aria-label="닫기" onClick={onClose}>
            ×
          </button>
        </header>

        {/* 제안 이름 · 발주처: 한 줄에 한 칸 */}
        <FieldBone />
        <FieldBone />
        {/* 발표 날짜 · 제안서 마감 / 발표 시간 · 질의응답 시간: 한 줄에 두 칸 */}
        <div className={styles.row}>
          <FieldBone />
          <FieldBone />
        </div>
        <div className={styles.row}>
          <FieldBone />
          <FieldBone />
        </div>
        <span className={`${skeleton.bone} ${styles.boneHelp}`} aria-hidden="true" />

        <footer className={styles.footer} aria-hidden="true">
          <span className={`${skeleton.bone} ${styles.boneButton}`} />
          <span className={`${skeleton.bone} ${styles.boneButton} ${styles.boneButtonWide}`} />
        </footer>
      </div>
    </dialog>
  );
}

// 라벨 한 줄 + 입력 칸 하나 자리
function FieldBone() {
  return (
    <div className={styles.field} aria-hidden="true">
      <span className={`${skeleton.bone} ${styles.boneLabel}`} />
      <span className={`${skeleton.bone} ${styles.boneInput}`} />
    </div>
  );
}
