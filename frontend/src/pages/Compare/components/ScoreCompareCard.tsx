// pages/Compare/components/ScoreCompareCard.tsx — 회차 비교 맨 위 카드 (피그마 v4 card.score)
// 위: 비교할 두 회차 고르기 + 빠른 비교(첫 회차와 / 직전 회차와) · 아래: 발표 점수 변화 + 회차별 점수 꺾은선
import type { CSSProperties } from 'react';
import type { CompareRound } from '@/types/api';
import { formatMonthDay } from '@/utils/date';
import {
  activeQuick,
  bestRound,
  itemScoreRows,
  scoreBasisChanged,
  scoreDelta,
  scoreSegments,
  scoreTicks,
  type ComparePair,
  type QuickMode,
} from '../compareRules';
import card from './compareCard.module.css';
import styles from './ScoreCompareCard.module.css';

interface ScoreCompareCardProps {
  rounds: CompareRound[]; // 회차 순, 2개 이상
  pair: ComparePair;
  onChangeFrom: (attemptId: number) => void;
  onChangeTo: (attemptId: number) => void;
  onQuick: (mode: QuickMode) => void;
}

const QUICK_BUTTONS: { mode: QuickMode; label: string }[] = [
  { mode: 'FIRST', label: '첫 회차와' },
  { mode: 'PREVIOUS', label: '직전 회차와' },
];

export function ScoreCompareCard({
  rounds,
  pair,
  onChangeFrom,
  onChangeTo,
  onQuick,
}: ScoreCompareCardProps) {
  const { from, to } = pair;
  const quick = activeQuick(rounds, pair);
  const delta = scoreDelta(pair);
  const basisChanged = scoreBasisChanged(pair);

  return (
    <section className={card.card}>
      <div className={styles.picker}>
        {/* 앞 회차는 뒤 회차보다 앞선 회차만, 뒤 회차는 앞 회차보다 뒤인 회차만 고를 수 있음 */}
        <RoundSelect
          label="비교할 앞 회차"
          value={from}
          options={rounds.filter((round) => round.attemptNo < to.attemptNo)}
          onChange={onChangeFrom}
        />
        <span className={styles.vs}>vs</span>
        <RoundSelect
          label="비교할 뒤 회차"
          value={to}
          options={rounds.filter((round) => round.attemptNo > from.attemptNo)}
          onChange={onChangeTo}
          filled
        />
        <div className={styles.segments} role="group" aria-label="빠른 비교">
          {QUICK_BUTTONS.map((button) => (
            <button
              key={button.mode}
              type="button"
              className={`${styles.segment} ${quick === button.mode ? styles.segmentOn : ''}`}
              aria-pressed={quick === button.mode}
              onClick={() => onQuick(button.mode)}
            >
              {button.label}
            </button>
          ))}
        </div>
      </div>

      <div className={styles.body}>
        <div className={styles.score}>
          <h2 className={styles.scoreTitle}>발표 점수</h2>
          <div className={styles.totals}>
            <p className={styles.total}>
              <span className={styles.totalRound}>{from.attemptNo}회차</span>
              <span className={styles.totalFrom}>{from.total100 ?? '–'}</span>
            </p>
            {/* 채점 기준이 다르면 화살표 없이 나란히 — 오르내림으로 읽히지 않게 */}
            {!basisChanged && <span className={styles.arrow}>→</span>}
            <p className={styles.total}>
              <span className={`${styles.totalRound} ${styles.totalRoundTo}`}>
                {to.attemptNo}회차
              </span>
              <span className={styles.totalTo}>{to.total100 ?? '–'}</span>
            </p>
            {delta !== null && (
              <span className={`${card.chip} ${card[delta.tone]}`}>{delta.text}</span>
            )}
            {basisChanged && <span className={`${card.chip} ${card.same}`}>채점 기준 다름</span>}
          </div>
          <ul className={styles.items}>
            {itemScoreRows(pair).map((row) => (
              <li key={row.key} className={styles.item}>
                <span className={styles.itemLabel}>{row.label}</span>
                <span className={styles.itemFrom}>{row.from ?? '–'} → </span>
                <span className={styles.itemTo}>{row.to ?? '–'}</span>
                {row.delta !== null && (
                  <span className={`${styles.itemDelta} ${styles[row.delta.tone]}`}>
                    {row.delta.text}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
        <ScoreLine rounds={rounds} pair={pair} />
      </div>
    </section>
  );
}

// ── 회차 고르기 칩: 보이는 모양은 칩이고, 그 위에 투명한 select를 덮어 브라우저 기본 목록으로 고름 ──

interface RoundSelectProps {
  label: string; // 화면 낭독기용 이름
  value: CompareRound;
  options: CompareRound[];
  onChange: (attemptId: number) => void;
  filled?: boolean; // 뒤 회차 = 채운 점
}

function RoundSelect({ label, value, options, onChange, filled = false }: RoundSelectProps) {
  return (
    <label className={styles.round}>
      <span className={`${styles.roundDot} ${filled ? styles.roundDotFilled : ''}`} />
      <span className={styles.roundNo}>{value.attemptNo}회차</span>
      <span className={styles.roundDate}>{formatMonthDay(value.date)}</span>
      <span className={styles.roundCaret} aria-hidden="true">
        ⌄
      </span>
      <select
        className={styles.roundSelect}
        aria-label={label}
        value={value.attemptId}
        onChange={(event) => onChange(Number(event.target.value))}
      >
        {options.map((round) => (
          <option key={round.attemptId} value={round.attemptId}>
            {round.attemptNo}회차 · {formatMonthDay(round.date)}
          </option>
        ))}
      </select>
    </label>
  );
}

// ── 회차별 점수 꺾은선 (피그마 chart.score-all, 높이 230) ──

const CHART_HEIGHT = 230;
const TICK_TOP = 25.5; // 맨 위 눈금 선의 높이
const TICK_SPAN = 155; // 맨 위 눈금 ~ 맨 아래 눈금 사이
const SCROLL_AFTER = 4; // 회차가 이보다 많으면 꺾은선을 가로로 밀어 봄 (12/4 QA 16)

function ScoreLine({ rounds, pair }: { rounds: CompareRound[]; pair: ComparePair }) {
  const ticks = scoreTicks(rounds);
  const [high, , low] = ticks;
  const best = bestRound(rounds);
  // 점수 → 위에서부터의 px, 회차 순서 → 0~1 (가로 자리는 CSS가 양 끝 여백을 빼고 계산)
  const y = (value: number) => TICK_TOP + ((high - value) / (high - low)) * TICK_SPAN;
  const x = (index: number) => (rounds.length === 1 ? 0.5 : index / (rounds.length - 1));
  const at = (index: number) => ({ '--x': x(index) }) as CSSProperties;
  const segments = scoreSegments(rounds);
  const fromIndex = rounds.indexOf(pair.from);
  const toIndex = rounds.indexOf(pair.to);

  // 회차가 넘치면(SCROLL_AFTER 넘게) 회차마다 일정한 너비를 주고 가로로 밀어 봄 — 다 보이되 점이 겹치지 않게
  const isScroll = rounds.length > SCROLL_AFTER;
  // 점선이 있을 때만 그 뜻을 꺾은선 아래에 적음 (#420 지원 님: 선은 낭독기에 읽히지 않아서)
  const hasDashed = segments.some((segment) => !segment.comparable);
  return (
    <div className={styles.chartArea}>
      <div className={`${styles.chartScroll} ${isScroll ? styles.chartScrollOn : ''}`}>
        <div
          className={styles.chart}
          style={isScroll ? ({ '--rounds': rounds.length } as CSSProperties) : undefined}
        >
          {ticks.map((tick) => (
            <div key={tick} className={styles.grid} style={{ top: y(tick) }}>
              <span className={styles.gridLabel}>{tick}</span>
            </div>
          ))}
          {/* 비교하는 두 회차 사이를 옅게 칠함 */}
          <div
            className={styles.range}
            style={{ '--x': x(fromIndex), '--span': x(toIndex) - x(fromIndex) } as CSSProperties}
          />
          {/* 선은 가로를 늘려도 되는 SVG(0~100 = %), 점·글자는 찌그러지면 안 돼서 HTML로 얹음 */}
          <svg
            className={styles.lineSvg}
            viewBox={`0 0 100 ${CHART_HEIGHT}`}
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            {/* 점수가 있는 회차는 모두 이음. 채점 기준이 바뀌는 곳은 점선 */}
            {segments.map((segment) => (
              <polyline
                key={`${segment.points[0].index}-${segment.comparable}`}
                className={`${styles.line} ${segment.comparable ? '' : styles.lineDashed}`}
                points={segment.points
                  .map(({ index, score }) => `${x(index) * 100},${y(score)}`)
                  .join(' ')}
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          <ol className={styles.points}>
            {rounds.map((round, index) => {
              const role = round === pair.from ? styles.from : round === pair.to ? styles.to : '';
              return (
                <li key={round.attemptId} className={role}>
                  {round.total100 !== null && (
                    <>
                      <span
                        className={styles.value}
                        style={{ ...at(index), top: y(round.total100) }}
                      >
                        {round === best && '★ '}
                        {round.total100}
                      </span>
                      <span
                        className={styles.dot}
                        style={{ ...at(index), top: y(round.total100) }}
                      />
                    </>
                  )}
                  <span className={styles.roundLabel} style={at(index)}>
                    {round.attemptNo}회차
                  </span>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
      {hasDashed && (
        <p className={styles.legend}>
          <span className={styles.legendDash} aria-hidden="true" />
          채점 기준이 바뀐 구간
        </p>
      )}
    </div>
  );
}
