// pages/Overview/components/RfpSummary.tsx — RFP에서 읽은 사업 요약 (RFP 분석이 생기기 전까지 빈 값)
import styles from './RfpSummary.module.css';

const EMPTY = '—';
const FIELDS = ['사업명', '발주처', '제안서 마감', '제안 발표'];

export function RfpSummary() {
  return (
    <dl className={styles.summary}>
      {FIELDS.map((label) => (
        <div key={label} className={styles.item}>
          <dt className={styles.label}>{label}</dt>
          <dd className={styles.value}>{EMPTY}</dd>
        </div>
      ))}
    </dl>
  );
}
