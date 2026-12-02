// pages/Compare/components/PairSummaryCard.tsx — 두 회차 요약 (피그마 v4 card.best-worst)
// 왼쪽: 가장 좋아진 항목(초록) · 오른쪽: 아직 목표 밖 항목(빨강). 무엇을 넣을지는 compareRules.pairSummary가 정함
import type { PairSummary, SummaryRow } from '../compareRules';
import card from './compareCard.module.css';
import styles from './PairSummaryCard.module.css';

interface PairSummaryCardProps {
  fromNo: number;
  toNo: number;
  summary: PairSummary;
}

export function PairSummaryCard({ fromNo, toNo, summary }: PairSummaryCardProps) {
  // 둘 다 비면 보여 줄 게 없어서 카드를 뺌
  if (summary.improved.length === 0 && summary.offTarget.length === 0) return null;

  return (
    <section className={card.card}>
      <h2 className={card.title}>
        {fromNo}회차 → {toNo}회차 요약
      </h2>
      <div className={styles.columns}>
        {summary.improved.length > 0 && (
          <SummaryColumn title="가장 좋아진 항목" tone="good" rows={summary.improved} />
        )}
        {summary.offTarget.length > 0 && (
          <SummaryColumn title="아직 목표 밖 항목" tone="bad" rows={summary.offTarget} />
        )}
      </div>
    </section>
  );
}

interface SummaryColumnProps {
  title: string;
  tone: 'good' | 'bad';
  rows: SummaryRow[];
}

function SummaryColumn({ title, tone, rows }: SummaryColumnProps) {
  return (
    <div className={`${styles.column} ${styles[tone]}`}>
      <h3 className={styles.columnTitle}>{title}</h3>
      <ul className={styles.rows}>
        {rows.map((row) => (
          <li key={row.key} className={styles.row}>
            <span className={styles.label}>{row.label}</span>
            <span className={styles.from}>{row.fromText} → </span>
            <span className={styles.to}>{row.toText}</span>
            <span className={`${card.chip} ${card.chipSmall} ${card[tone]}`}>{row.chip}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
