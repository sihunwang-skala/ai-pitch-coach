// pages/Report/components/MetricTable.tsx — 전달 지표 표 (피그마 v4 section.card.metrics)
// 엔진이 잰 지표마다 이름 · 값 · 범위 안/밖. 기준은 엔진 기준표의 만점 기준 (지표 점수 5점 = 범위 안)
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ReportRangeMetric } from '@/types/api';
import styles from '../ReportPage.module.css';
import table from './MetricTable.module.css';

interface MetricTableProps {
  metrics: ReportRangeMetric[]; // 잰 지표 전부, 항목 순서
}

export function MetricTable({ metrics }: MetricTableProps) {
  return (
    <section className={styles.card}>
      <header className={styles.cardHead}>
        <h2 className={styles.cardTitle}>전달 지표</h2>
        {/* 피그마는 '권장 범위 기준'이지만, 줄마다 보이는 기준 글('~이면 만점')과 말을 맞춤 (#84 리뷰) */}
        <span className={styles.cardHint}>만점 기준을 채우면 범위 안</span>
      </header>

      {metrics.length === 0 ? (
        <p className={styles.empty}>이 회차에서 잰 지표가 없어요.</p>
      ) : (
        <table className={table.table}>
          <thead>
            <tr>
              <th scope="col">지표</th>
              <th scope="col" className={table.value}>
                값
              </th>
              <th scope="col" className={table.state}>
                상태
              </th>
            </tr>
          </thead>
          <tbody>
            {metrics.map((metric, index) => (
              <tr key={metric.metric ?? index}>
                {/* 만점 기준(예 '80% 이상이면 만점')은 이름 아래 작게 — 왜 범위 밖인지 바로 보이게 */}
                <td>
                  <span className={table.name}>{metric.label ?? '지표'}</span>
                  {metric.target !== null && <span className={table.target}>{metric.target}</span>}
                </td>
                <td className={`${table.value} ${table.valueText}`}>{metric.valueText ?? '–'}</td>
                <td className={table.state}>
                  <span className={`${shared.chip} ${metric.inRange ? shared.good : shared.warn}`}>
                    {metric.inRange ? '범위 안' : '범위 밖'}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
