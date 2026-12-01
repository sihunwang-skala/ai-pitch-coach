// pages/Report/QaReportPendingPage.tsx — 질의응답 리포트 탭 (아직 준비 중)
// 질의응답 결과(평가위원별 판정·답변 통계)를 받는 API가 아직 없어서 안내만. 리포트 머리(RehearsalLayout) 아래 흰 카드
import styles from './ReportPage.module.css';

export function QaReportPendingPage() {
  return (
    <section className={`${styles.card} ${styles.pending}`}>
      <h2 className={styles.cardTitle}>질의응답 리포트는 준비 중이에요</h2>
      <p className={styles.pendingText}>
        질의응답 연습은 지금도 할 수 있어요. 평가위원별 판정과 답변 기록은 곧 여기에서 볼 수 있게
        할게요.
      </p>
    </section>
  );
}
