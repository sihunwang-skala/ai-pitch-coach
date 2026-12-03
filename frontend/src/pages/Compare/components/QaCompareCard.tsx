// pages/Compare/components/QaCompareCard.tsx — 질의응답 지표 비교 (피그마 v4 card.qa-compare)
// 회차마다 질문 수가 달라서 횟수가 아니라 비율로 비교함. 칸마다 두 회차 막대 + 목표 선
import type { CSSProperties } from 'react';
import type { QaCompare, QaTile } from '../compareRules';
import card from './compareCard.module.css';
import styles from './QaCompareCard.module.css';

interface QaCompareCardProps {
  fromNo: number;
  toNo: number;
  qa: QaCompare;
}

export function QaCompareCard({ fromNo, toNo, qa }: QaCompareCardProps) {
  return (
    <section className={card.card}>
      <header className={card.head}>
        <h2 className={card.title}>질의응답 지표 비교</h2>
        <p className={styles.note}>
          <strong>{qa.questionText}</strong>
          <span>· 비율로 비교</span>
        </p>
      </header>
      <div className={card.row}>
        {qa.tiles.map((tile) => (
          <QaTileView key={tile.key} tile={tile} fromNo={fromNo} toNo={toNo} />
        ))}
      </div>
    </section>
  );
}

// 질의응답 지표를 비교할 수 없을 때 — 지표 대신 안내만 (문구는 compareRules.qaUnavailableMessage)
export function QaCompareUnavailable({ message }: { message: string }) {
  return (
    <section className={card.card}>
      <header className={card.head}>
        <h2 className={card.title}>질의응답 지표 비교</h2>
      </header>
      <p className={styles.empty}>{message}</p>
    </section>
  );
}

// 분모가 0인 회차(받은 꼬리질문 없음)는 0%가 아니라 '–'
function percentText(percent: number | null): string {
  return percent === null ? '–' : `${percent}%`;
}

const INSIDE_MIN_PERCENT = 30; // 막대가 이보다 낮으면 값 글자가 막대 안에 안 들어가서 위에 씀

function QaTileView({ tile, fromNo, toNo }: { tile: QaTile; fromNo: number; toNo: number }) {
  const inside = (tile.to.percent ?? 0) >= INSIDE_MIN_PERCENT;
  return (
    <div className={styles.tile}>
      <div className={styles.head}>
        <div className={styles.titles}>
          <h3 className={card.tileTitle}>{tile.title}</h3>
          <p className={styles.formula}>
            {tile.formula}
            <span className={styles.direction}>
              {tile.higherIsBetter ? '높을수록 좋음' : '낮을수록 좋음'}
            </span>
          </p>
        </div>
        <div className={styles.chips}>
          {tile.delta !== null && (
            <span className={`${card.chip} ${card[tile.delta.tone]}`}>{tile.delta.text}</span>
          )}
          {tile.goal !== null && (
            <span className={`${card.chip} ${card.chipSmall} ${card[tile.goal.tone]}`}>
              {tile.goal.text}
            </span>
          )}
        </div>
      </div>
      {/* 막대 칸: 바닥 선에서 위로 100% = 136px. 목표를 채운 쪽을 옅은 초록으로 칠하고 목표 높이에 점선 */}
      <div
        className={`${styles.bars} ${tile.higherIsBetter ? styles.higher : styles.lower}`}
        style={{ '--target': tile.targetPercent } as CSSProperties}
      >
        <div className={styles.band} />
        <div className={styles.targetLine} />
        <span className={styles.targetText}>{tile.targetText}</span>
        <div
          className={styles.column}
          style={{ '--value': tile.from.percent ?? 0 } as CSSProperties}
        >
          <span className={styles.value}>{percentText(tile.from.percent)}</span>
          <span className={styles.bar} />
          <span className={styles.round}>{fromNo}회차</span>
          <span className={styles.fraction}>{tile.from.fraction}</span>
        </div>
        <div
          className={`${styles.column} ${styles.to} ${inside ? styles.inside : ''}`}
          style={{ '--value': tile.to.percent ?? 0 } as CSSProperties}
        >
          <span className={styles.value}>{percentText(tile.to.percent)}</span>
          <span className={styles.bar} />
          <span className={styles.round}>{toNo}회차</span>
          <span className={styles.fraction}>{tile.to.fraction}</span>
        </div>
      </div>
    </div>
  );
}
