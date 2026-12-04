// pages/Report/components/ScoreSummary.tsx — 점수 영역 (피그마 v5 div.score-summary)
// 왼쪽: 이번 발표 점수(100점 도넛) · 바로 앞 회차보다 몇 점 · 몇 개 항목 평균
// 오른쪽: 회차별 종합 점수 꺾은선 (서버가 이번 회차와 나란히 둘 수 있는 회차만 골라 줌)
import { useId } from 'react';
import type { ReportItem, ReportScore, ReportScorePoint } from '@/types/api';
import { fiveItemBasisText, pickScoreTrend, reportScoreLabel, usesFiveItemTotal, type ScoreTrend } from '../reportRules';
import styles from './ScoreSummary.module.css';

interface ScoreSummaryProps {
  score: ReportScore;
  items: ReportItem[];
  rubricVersion: string | null;
  holdMessage?: string | null;
}

export function ScoreSummary(props: ScoreSummaryProps) {
  const { score } = props;
  const trend = pickScoreTrend(score);
  return (
    <div className={styles.summary}>
      <TotalScoreCard {...props} trend={trend} />
      <ScoreTrendCard history={score.history} trend={trend} />
    </div>
  );
}

// ── 이번 발표 점수 ──

const DONUT_SIZE = 136;
const DONUT_STROKE = 14;
const DONUT_RADIUS = (DONUT_SIZE - DONUT_STROKE) / 2;
const DONUT_LENGTH = 2 * Math.PI * DONUT_RADIUS; // 원 둘레 = 다 찬 고리 길이

function TotalScoreCard({ score, items, rubricVersion, holdMessage, trend }: ScoreSummaryProps & { trend: ScoreTrend }) {
  const total = score.total100;
  const labels = items
    .filter((item) => item.inTotal && item.score100 !== null && item.label)
    .map((item) => item.label)
    .join(' · ');
  // 고리를 점수만큼만 그림: 선을 "점수 길이만큼 그리고 나머지는 비움"으로 끊어서 표현 (strokeDasharray)
  const filled = total === null ? 0 : (DONUT_LENGTH * total) / 100;

  return (
    <section className={`${styles.card} ${styles.totalCard}`}>
      <h2 className={styles.cardTitle}>이번 {reportScoreLabel(items, rubricVersion)}</h2>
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
      {trend.previous !== null && <DeltaChip {...trend.previous} />}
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

// ── 회차별 종합 점수 ──

const PLOT_HEIGHT = 130; // 점이 찍히는 높이 (아래 회차 이름 칸 제외)
const PLOT_TOP = 18; // 맨 위 눈금(100) 위치. 위에 점수 글자가 들어갈 자리

// 세로 눈금: 보통 50~100. 50점 아래 회차가 있으면 0부터 (피그마는 50·75·100)
function yTicks(history: ReportScorePoint[]): number[] {
  const lowest = Math.min(...history.map((point) => point.total100 ?? 100));
  return lowest < 50 ? [0, 50, 100] : [50, 75, 100];
}

// 점수가 있는 점 (TS가 filter 뒤에도 total100을 number로 알게 하는 표시)
type ScoredPoint = ReportScorePoint & { total100: number; left: number };

function ScoreTrendCard({ history, trend }: { history: ReportScorePoint[]; trend: ScoreTrend }) {
  // 그라데이션 이름이 화면에서 겹치지 않게. useId의 특수 문자(«:»)는 그림으로 내보낼 때 url(#…)을 깨뜨려서 뺌
  const gradientId = `score-area-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const ticks = yTicks(history);
  const min = ticks[0];
  // 점수 → 위에서부터의 px, 회차 순서 → 왼쪽에서부터의 %
  const y = (value: number) => PLOT_TOP + ((100 - value) / (100 - min)) * PLOT_HEIGHT;
  const x = (index: number) =>
    history.length === 1 ? 50 : 8 + (index / (history.length - 1)) * 84; // 양 끝 8%는 글자 자리
  const points = history
    .map((point, index) => ({ ...point, left: x(index) }))
    .filter((point): point is ScoredPoint => point.total100 !== null);
  const lastIndex = history.length - 1;

  // 선·그 아래 옅은 면은 가로를 늘려도 되는 SVG(0~100 = %), 점·글자는 찌그러지면 안 돼서 HTML로 얹음
  const line = points.map((point) => `${point.left},${y(point.total100)}`).join(' ');
  const bottom = y(min);
  const area =
    points.length > 1
      ? `${points[0].left},${bottom} ${line} ${points[points.length - 1].left},${bottom}`
      : '';

  return (
    <section className={`${styles.card} ${styles.trendCard}`}>
      <header className={styles.trendHead}>
        <h2 className={styles.cardTitle}>회차별 종합 점수</h2>
        <span className={styles.trendHint}>
          {trend.pointCount}개 회차 비교
          {trend.fromFirst !== null &&
            ` · 처음보다 ${trend.fromFirst > 0 ? '+' : ''}${trend.fromFirst}점`}
        </span>
      </header>
      <div className={styles.chart}>
        {ticks.map((tick) => (
          <div key={tick} className={styles.grid} style={{ top: y(tick) }}>
            <span className={styles.gridLabel}>{tick}</span>
          </div>
        ))}
        <div className={styles.plot}>
          <svg
            className={styles.lineSvg}
            viewBox={`0 0 100 ${PLOT_TOP + PLOT_HEIGHT}`}
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" className={styles.areaTop} />
                <stop offset="100%" className={styles.areaBottom} />
              </linearGradient>
            </defs>
            {area !== '' && <polygon points={area} fill={`url(#${gradientId})`} />}
            <polyline
              className={styles.line}
              fill="none"
              points={line}
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          <ol className={styles.points}>
            {history.map((point, index) => {
              const current = index === lastIndex;
              const left = `${x(index)}%`;
              return (
                <li key={point.attemptId} className={current ? styles.current : undefined}>
                  {point.total100 !== null && (
                    <>
                      <span className={styles.value} style={{ left, top: y(point.total100) }}>
                        {point.total100}점
                      </span>
                      <span className={styles.dot} style={{ left, top: y(point.total100) }} />
                    </>
                  )}
                  <span className={styles.round} style={{ left }}>
                    {point.attemptNo}회차
                  </span>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </section>
  );
}
