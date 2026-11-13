// pages/Compare/components/MetricTable.tsx — 회차별 지표 표 (지표 한 줄에 회차별 값과 변화)
import { Badge } from '@/components';
import type { CompareAttempt, CompareMetric } from '@/types/api';
import { formatAttemptNo } from '../metricText';
import styles from './MetricTable.module.css';

interface MetricTableProps {
  attempts: CompareAttempt[];
  metrics: CompareMetric[];
}

export function MetricTable({ attempts, metrics }: MetricTableProps) {
  return (
    <div className={styles.wrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th className={styles.name}>지표</th>
            {attempts.map((attempt) => (
              <th key={attempt.attemptId}>{formatAttemptNo(attempt)}</th>
            ))}
            <th>변화</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map((metric) => (
            <tr key={metric.key}>
              <th scope="row">{metric.label}</th>
              {/* values는 attempts와 순서·길이가 같아서, 같은 자리의 회차 번호를 key로 씀 */}
              {attempts.map((attempt, index) => (
                <td key={attempt.attemptId}>{metric.values[index] ?? '—'}</td>
              ))}
              <td>
                {metric.deltaText === null ? (
                  '—'
                ) : (
                  <Badge level={metric.deltaLevel} text={metric.deltaText} />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
