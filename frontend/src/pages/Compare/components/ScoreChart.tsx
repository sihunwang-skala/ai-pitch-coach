// pages/Compare/components/ScoreChart.tsx — 회차별 발표 점수 막대. 막대를 누르면 그 회차의 발표 리포트로 이동
import type { CompareAttempt } from '@/types/api';
import { formatAttemptNo } from '../metricText';
import styles from './ScoreChart.module.css';

const BAR_PX_PER_POINT = 1.6; // 점수 1점당 막대 높이 (100점 = 160px)

interface ScoreChartProps {
  attempts: CompareAttempt[]; // 회차 번호 오름차순
  onSelect: (attemptId: number) => void;
}

export function ScoreChart({ attempts, onSelect }: ScoreChartProps) {
  return (
    <div className={styles.chart}>
      {attempts.map((attempt, index) => {
        // 마지막 회차(가장 최근)만 진한 보라
        const isLatest = index === attempts.length - 1;
        // 100점 (서버가 반올림한 정수). 점수가 없는 회차(측정 못 함)는 '–'에 막대 없이 (#246 인서 님)
        const scoreText = attempt.score === null ? '–' : `${attempt.score}`;
        const scoreLabel = attempt.score === null ? '점수 없음' : `${scoreText}점`;

        return (
          <button
            key={attempt.attemptId}
            type="button"
            className={styles.col}
            aria-label={`${formatAttemptNo(attempt)} 발표 리포트 보기 (${scoreLabel})`}
            onClick={() => onSelect(attempt.attemptId)}
          >
            <span className={styles.score}>{scoreText}</span>
            <span
              className={isLatest ? `${styles.bar} ${styles.latest}` : styles.bar}
              style={{ height: `${(attempt.score ?? 0) * BAR_PX_PER_POINT}px` }}
            />
            <span className={styles.label}>{formatAttemptNo(attempt)}</span>
          </button>
        );
      })}
    </div>
  );
}
