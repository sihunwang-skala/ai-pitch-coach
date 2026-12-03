// pages/Qa/components/QaDoneDialog.tsx — 연습을 끝냈을 때 뜨는 창 (피그마 '질의응답 연습 — 연습을 끝냈을 때')
// 칩(연습 끝) + 제목 + 설명 + 버튼 셋
// 틀린 질문은 음성 서버가 다음 연습에 알아서 다시 내므로 '다음 연습 시작'은 시작 전 화면으로 보내기만 함
import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { getDoneText } from '../qaDone';
import styles from '@/styles/dialog.module.css';

interface QaDoneDialogProps {
  proposalId: number;
  reportPath: string | null;
  answeredCount: number; // 끝낸 답변 수
  isTimeUp: boolean; // 연습 시간이 다 돼서 끝났는지
  onClose: () => void; // 창을 닫았을 때 (Esc 포함)
}

export function QaDoneDialog({
  proposalId,
  reportPath,
  answeredCount,
  isTimeUp,
  onClose,
}: QaDoneDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const text =
    reportPath && answeredCount === 0
      ? { title: '연습을 마쳤어요', description: '마지막 답변을 확인하는 중이에요.' }
      : getDoneText(reportPath ? answeredCount : 0, isTimeUp);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  // '다음 연습 시작'을 눌렀을 때: 시작 전 화면으로
  function handleGoNext() {
    navigate(paths.qa(proposalId));
  }

  // '제안 홈으로'를 눌렀을 때
  function handleGoHome() {
    navigate(paths.home(proposalId));
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="qa-done-title"
      onClose={onClose}
    >
      <span className={`${shared.chip} ${shared.good}`}>연습 끝</span>
      <h2 id="qa-done-title" className={styles.title}>
        {text.title}
      </h2>
      <p className={styles.text}>{text.description}</p>
      <div className={shared.actions}>
        {reportPath && (
          <button type="button" className={shared.primary} onClick={() => navigate(reportPath)}>
            질의응답 리포트 보기
          </button>
        )}
        <button type="button" className={shared.outline} onClick={handleGoNext}>
          다음 연습 시작
        </button>
        <button type="button" className={shared.outline} onClick={handleGoHome}>
          제안 홈으로
        </button>
      </div>
    </dialog>
  );
}
