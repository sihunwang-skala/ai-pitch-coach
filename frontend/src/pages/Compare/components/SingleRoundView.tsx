// pages/Compare/components/SingleRoundView.tsx — 연습을 한 번만 했을 때의 회차 비교 (피그마 v4 '회차 비교 (회차 1개)')
// 비교할 회차가 없으니 안내 + 그 회차 결과만 보여 줌
import type { CompareRound, CompareTargets } from '@/types/api';
import { formatMonthDay } from '@/utils/date';
import { singleTiles } from '../compareRules';
import styles from './SingleRoundView.module.css';

interface SingleRoundViewProps {
  round: CompareRound;
  targets: CompareTargets;
  onOpenReport: () => void; // 그 회차의 발표 리포트로
}

export function SingleRoundView({ round, targets, onOpenReport }: SingleRoundViewProps) {
  const nextNo = round.attemptNo + 1;
  return (
    <div className={styles.page}>
      <section className={styles.card}>
        <span className={styles.countChip}>회차 1개</span>
        <h1 className={styles.title}>비교하려면 발표를 한 번 더 해 주세요</h1>
        <p className={styles.text}>
          지금은 {round.attemptNo}회차 결과만 있어요. {nextNo}회차를 마치면 무엇이 달라졌는지 나란히
          보여 드려요.
        </p>
        <button type="button" className={styles.button} onClick={onOpenReport}>
          {round.attemptNo}회차 리포트 보기
        </button>
      </section>

      <section className={styles.card}>
        <header className={styles.head}>
          <h2 className={styles.headTitle}>{round.attemptNo}회차 결과</h2>
          <span className={styles.headDate}>{formatMonthDay(round.date)}</span>
        </header>
        <ul className={styles.tiles}>
          {singleTiles(round, targets).map((tile) => (
            <li key={tile.key} className={styles.tile}>
              <span className={styles.tileLabel}>{tile.label}</span>
              <p className={styles.tileValue}>
                <span className={`${styles.tileNumber} ${tile.accent ? styles.accent : ''}`}>
                  {tile.value}
                </span>
                {tile.unit !== null && <span className={styles.tileUnit}>{tile.unit}</span>}
              </p>
              {tile.warn !== null && <span className={styles.warnChip}>{tile.warn}</span>}
            </li>
          ))}
        </ul>
        <p className={styles.foot}>
          {nextNo}회차부터는 회차별 점수 그래프와 지표 비교가 여기에 나와요.
        </p>
      </section>
    </div>
  );
}
