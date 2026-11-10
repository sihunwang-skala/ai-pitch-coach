// pages/Rehearsal/RehearsalSidePanel.tsx — '제안 발표 준비' 왼쪽 패널 (발표 자료·영상, 발표 성향)
// 발표 리포트·회차 비교가 같이 쓰는 패널이라 한 번만 만듦. 내용은 담당자가 채움
import styles from './RehearsalLayout.module.css';

export function RehearsalSidePanel() {
  return (
    <>
      <h2 className={styles.panelTitle}>발표 자료·영상</h2>
      <p className={styles.panelText}>준비 중이에요</p>
    </>
  );
}
