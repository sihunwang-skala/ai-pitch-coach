// pages/Rehearsal/components/LiveMetrics.tsx — 실시간 발표 오른쪽의 '실시간 지표' 카드 (피그마 v4 live-metrics)
import shared from '../shared.module.css';
import styles from './LiveMetrics.module.css';

export type MetricTone = 'good' | 'warn' | 'neutral';

export interface LiveMetric {
  key: string;
  label: string; // 예 '말 빠르기'
  value: number | null; // 아직 못 쟀으면 null
  unit: string | null; // 예 '음절/분'. null이면 숫자 줄을 안 보이고 칩·막대만 (목소리 크기)
  ratio: number; // 막대가 찬 정도 0~1
  tone: MetricTone;
  status: string; // 칩 문구, 예 '조금 빨라요'
  note: string | null; // 아래 작은 글씨, 예 '권장 260–300'
}

interface LiveMetricsProps {
  metrics: LiveMetric[];
  isMeasuring: boolean; // 녹화 중이면 true
}

export function LiveMetrics({ metrics, isMeasuring }: LiveMetricsProps) {
  return (
    <aside className={styles.card}>
      <header className={styles.header}>
        <h2 className={styles.title}>실시간 지표</h2>
        <span className={`${shared.chip} ${isMeasuring ? shared.good : shared.neutral}`}>
          {isMeasuring ? '측정 중' : '대기'}
        </span>
      </header>

      <ul className={styles.list}>
        {metrics.map((metric) => (
          <li key={metric.key} className={styles.metric}>
            <div className={styles.metricHead}>
              <span className={styles.label}>{metric.label}</span>
              <span className={`${shared.chip} ${shared[metric.tone]}`}>{metric.status}</span>
            </div>
            {metric.unit !== null && (
              <p className={styles.value}>
                <strong>{metric.value ?? '–'}</strong>
                <span className={styles.unit}>{metric.unit}</span>
              </p>
            )}
            <span className={styles.bar} aria-hidden="true">
              <span
                className={`${styles.fill} ${metric.tone === 'warn' ? styles.fillWarn : ''}`}
                style={{ width: `${metric.ratio * 100}%` }}
              />
            </span>
            {metric.note !== null && <small className={styles.note}>{metric.note}</small>}
          </li>
        ))}
      </ul>

      <small className={styles.note}>
        지표는 2초마다 바뀌어요.
        <br />
        녹화 중 어림값이라 리포트와 다를 수 있어요.
      </small>
    </aside>
  );
}
