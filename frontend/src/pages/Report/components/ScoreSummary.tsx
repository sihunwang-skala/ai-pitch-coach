// pages/Report/components/ScoreSummary.tsx — 이번 발표 점수 (리포트 첫 화면 '이번 회차에서 고칠 것' 카드의 맨 왼쪽 칸)
// 100점 도넛 · 바로 앞 회차보다 몇 점 · 총점에 반영한 항목
// 회차별 종합 점수 꺾은선은 뺌 — 회차끼리는 회차 비교 화면에서 봄 (12/4 QA 24번 인서 님)
// 제목은 총점 항목이 말하기 항목뿐이면 '말하기 점수' (#409 W-F2)
import type { ReportItem, ReportScore } from '@/types/api';
import { fiveItemBasisText, pickScoreTrend, reportScoreLabel, usesFiveItemTotal } from '../reportRules';
import styles from './ScoreSummary.module.css';

const DONUT_SIZE = 112;
const DONUT_STROKE = 12;
const DONUT_RADIUS = (DONUT_SIZE - DONUT_STROKE) / 2;
const DONUT_LENGTH = 2 * Math.PI * DONUT_RADIUS; // 원 둘레 = 다 찬 고리 길이

interface ScoreSummaryProps {
  score: ReportScore;
  items: ReportItem[];
  rubricVersion: string | null;
  holdMessage?: string | null;
}

export function ScoreSummary({ score, items, rubricVersion, holdMessage }: ScoreSummaryProps) {
  const total = score.total100;
  const { previous } = pickScoreTrend(score);
  const title = `이번 ${reportScoreLabel(items, rubricVersion)}`;
  const labels = items
    .filter((item) => item.inTotal && item.score100 !== null && item.label)
    .map((item) => item.label)
    .join(' · ');
  // 고리를 점수만큼만 그림: 선을 "점수 길이만큼 그리고 나머지는 비움"으로 끊어서 표현 (strokeDasharray)
  const filled = total === null ? 0 : (DONUT_LENGTH * total) / 100;

  return (
    <section className={styles.score} aria-label={title}>
      <h3 className={styles.title}>{title}</h3>
      <div className={styles.donut}>
        <svg
          width={DONUT_SIZE}
          height={DONUT_SIZE}
          viewBox={`0 0 ${DONUT_SIZE} ${DONUT_SIZE}`}
          aria-hidden="true"
        >
          <circle
            className={styles.donutTrack}
            cx={DONUT_SIZE / 2}
            cy={DONUT_SIZE / 2}
            r={DONUT_RADIUS}
            strokeWidth={DONUT_STROKE}
          />
          {/* 12시에서 시작해 시계 방향으로 차도록 -90도 돌림 */}
          <circle
            className={styles.donutValue}
            cx={DONUT_SIZE / 2}
            cy={DONUT_SIZE / 2}
            r={DONUT_RADIUS}
            strokeWidth={DONUT_STROKE}
            strokeDasharray={`${filled} ${DONUT_LENGTH}`}
            transform={`rotate(-90 ${DONUT_SIZE / 2} ${DONUT_SIZE / 2})`}
          />
        </svg>
        <p className={styles.donutText}>
          <span className={styles.donutNumber}>{total ?? '–'}</span>
          <span className={styles.donutMax}>/ 100</span>
        </p>
      </div>
      {previous !== null && <DeltaChip {...previous} />}
      <p className={styles.basis}>
        {usesFiveItemTotal(rubricVersion)
          ? fiveItemBasisText(score)
          : total === null
            ? '이번 회차는 점수 산출을 보류했어요'
            : `총점에 반영한 항목 ${score.basisUsed}개`}
        {total !== null && labels && ` · ${labels}`}
        {total === null && holdMessage && ` · ${holdMessage}`}
      </p>
    </section>
  );
}

function DeltaChip({ attemptNo, diff }: { attemptNo: number; diff: number }) {
  if (diff === 0) {
    return (
      <p className={`${styles.chip} ${styles.chipSame}`}>
        <span className={styles.chipStrong}>{attemptNo}회차와 같음</span>
      </p>
    );
  }
  const up = diff > 0;
  return (
    <p className={`${styles.chip} ${up ? styles.chipUp : styles.chipDown}`}>
      <span className={styles.chipStrong}>
        {up ? '▲' : '▼'} {Math.abs(diff)}점
      </span>
      <span>{attemptNo}회차보다</span>
    </p>
  );
}
