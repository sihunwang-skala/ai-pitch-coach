// pages/Documents/components/ConditionsCard.tsx — '3. 발표 조건' 카드 (피그마 section.card.conditions)
// 값은 제안을 만들 때 정한 것 (제안 상세의 presentationMinutes · qaMinutes). 여기서는 보여 주기만 함
import { formatMinutes } from '../sideCards';
import styles from './cards.module.css';

interface ConditionsCardProps {
  presentationMinutes: number | null | undefined; // 제안 상세를 받기 전이면 undefined
  qaMinutes: number | null | undefined;
}

export function ConditionsCard({ presentationMinutes, qaMinutes }: ConditionsCardProps) {
  return (
    <section className={`${styles.card} ${styles.loose}`}>
      <header className={styles.head}>
        <h2 className={styles.title}>3. 발표 조건</h2>
      </header>
      <dl className={styles.stats}>
        <div className={styles.stat}>
          <dt className={styles.sub}>발표 제한 시간</dt>
          <dd className={styles.statValue}>{formatMinutes(presentationMinutes)}</dd>
        </div>
        <div className={styles.stat}>
          <dt className={styles.sub}>질의응답 시간</dt>
          <dd className={styles.statValue}>{formatMinutes(qaMinutes)}</dd>
        </div>
      </dl>
    </section>
  );
}
