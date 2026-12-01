// pages/Qa/components/QaDoneDialog.tsx — 연습을 끝냈을 때 뜨는 창 (피그마 '질의응답 연습 — 연습을 끝냈을 때')
// 칩(연습 끝) + 제목 + 설명 + 숫자 세 칸 + 버튼 셋
// '약한 질문'은 답변 분석이 끝나야 알 수 있는데, 분석 결과를 받는 API가 아직 없어서 지금은 늘 '분석 중'
import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { formatClock } from '@/utils/duration';
import { getAverageAnswerSec, getDoneText } from '../qaDone';
import styles from './QaDoneDialog.module.css';

interface QaDoneDialogProps {
  proposalId: number;
  answeredCount: number; // 끝낸 답변 수
  totalAnswerSec: number; // 답변한 시간을 모두 더한 값(초)
  isTimeUp: boolean; // 연습 시간이 다 돼서 끝났는지
  onClose: () => void; // 창을 닫았을 때 (Esc 포함)
}

export function QaDoneDialog({
  proposalId,
  answeredCount,
  totalAnswerSec,
  isTimeUp,
  onClose,
}: QaDoneDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const text = getDoneText(answeredCount, isTimeUp);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  const answeredLabel = `${answeredCount}개`;
  const averageLabel =
    answeredCount === 0 ? '-' : formatClock(getAverageAnswerSec(totalAnswerSec, answeredCount));

  // '질의응답 리포트 보기'를 눌렀을 때
  function handleGoReport() {
    navigate(paths.qaReport(proposalId));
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
      <ul className={styles.stats}>
        <li className={styles.stat}>
          <span className={styles.statLabel}>답한 질문</span>
          <strong className={styles.statValue}>{answeredLabel}</strong>
        </li>
        <li className={styles.stat}>
          <span className={styles.statLabel}>약한 질문</span>
          <strong className={`${styles.statValue} ${styles.pending}`}>분석 중</strong>
        </li>
        <li className={styles.stat}>
          <span className={styles.statLabel}>평균 답변 시간</span>
          <strong className={styles.statValue}>{averageLabel}</strong>
        </li>
      </ul>
      <div className={shared.actions}>
        <button type="button" className={shared.primary} onClick={handleGoReport}>
          질의응답 리포트 보기
        </button>
        {/* 분석 결과를 받을 수 있게 되면 켬 */}
        <button type="button" className={shared.outline} disabled>
          약한 질문만 다시 연습
        </button>
        <button type="button" className={shared.outline} onClick={handleGoHome}>
          제안 홈으로
        </button>
      </div>
    </dialog>
  );
}
