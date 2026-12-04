// pages/Compare/components/DeliveryCompareCard.tsx — 발표 지표 비교 (피그마 v4 card.delivery-compare)
// 위: 발표 시간 막대(제한 시간 안 · 초과) · 아래: 군말 · 시선 유지 · 핵심 키워드
import type { CSSProperties } from 'react';
import {
  labelSide,
  labelsOverlap,
  type DeltaChip,
  type FillerCompare,
  type GazeCompare,
  type KeywordCompare,
  type TimeCompare,
} from '../compareRules';
import card from './compareCard.module.css';
import styles from './DeliveryCompareCard.module.css';

interface DeliveryCompareCardProps {
  fromNo: number;
  toNo: number;
  time: TimeCompare | null; // 두 회차 다 잰 값이 없는 지표는 null → 그 칸을 뺌 (한 회차만 없으면 그 회차는 '–')
  filler: FillerCompare | null;
  gaze: GazeCompare | null;
  keyword: KeywordCompare | null;
}

export function DeliveryCompareCard({
  fromNo,
  toNo,
  time,
  filler,
  gaze,
  keyword,
}: DeliveryCompareCardProps) {
  if (time === null && filler === null && gaze === null && keyword === null) return null;
  const rounds = { fromNo, toNo };

  return (
    <section className={card.card}>
      <h2 className={card.title}>발표 지표 비교</h2>
      {time !== null && <TimeRow time={time} {...rounds} />}
      {/* 핵심 키워드 칸은 늘 둠 — 키워드가 없으면 없다고 알림 (12/4 QA 17) */}
      <div className={card.row}>
        {filler !== null && <FillerTile filler={filler} {...rounds} />}
        {gaze !== null && <GazeTile gaze={gaze} {...rounds} />}
        <KeywordTile keyword={keyword} {...rounds} />
      </div>
    </section>
  );
}

interface RoundNos {
  fromNo: number;
  toNo: number;
}

const NO_VALUE = '–'; // 못 잰 회차의 값

// 변화 칩: 두 회차 다 잰 때만
function DeltaChipView({ delta }: { delta: DeltaChip | null }) {
  if (delta === null) return null;
  return <span className={`${card.chip} ${card[delta.tone]}`}>{delta.text}</span>;
}

// ── 발표 시간 ──

const LABEL_CLASS = {
  center: styles.labelCenter,
  start: styles.labelStart,
  end: styles.labelEnd,
};

function TimeRow({ time, fromNo, toNo }: { time: TimeCompare } & RoundNos) {
  const { fromAt, toAt } = time;
  const hasChips = time.delta !== null || time.status !== null;
  return (
    <div className={styles.time}>
      <div className={styles.timeTitles}>
        <h3 className={card.tileTitle}>발표 시간</h3>
        {time.limitMinutes !== null && (
          <p className={styles.timeLimit}>제한 {time.limitMinutes}분</p>
        )}
      </div>
      {fromAt !== null || toAt !== null ? (
        // 한 회차를 못 쟀으면 잰 회차의 점만 그림
        <div
          className={`${styles.rangeBar} ${time.toOver ? styles.over : ''}`}
          style={{ '--from': fromAt ?? 0, '--to': toAt ?? 0 } as CSSProperties}
        >
          <div className={styles.zoneWithin} />
          <div className={styles.zoneOver} />
          <span className={styles.zoneWithinText}>{time.limitMinutes}분 이내</span>
          <span className={styles.zoneOverText}>제한 초과</span>
          <div className={styles.limitLine} />
          {fromAt !== null && toAt !== null && <div className={styles.connector} />}
          {fromAt !== null && <span className={styles.fromDot} />}
          {toAt !== null && <span className={styles.toDot} />}
          {fromAt !== null && (
            <span
              className={`${styles.fromLabel} ${LABEL_CLASS[labelSide(fromAt, toAt)]} ${
                toAt !== null && labelsOverlap(fromAt, toAt) ? styles.labelLift : ''
              }`}
            >
              {fromNo}회차 {time.fromText}
            </span>
          )}
          {toAt !== null && (
            <span className={`${styles.toLabel} ${LABEL_CLASS[labelSide(toAt, fromAt)]}`}>
              {toNo}회차 {time.toText}
            </span>
          )}
        </div>
      ) : (
        // 제한 시간을 안 정했으면 막대 없이 값만
        <p className={styles.timePlain}>
          <span className={styles.bigFrom}>{time.fromText}</span>
          <span className={styles.bigArrow}>→</span>
          <span className={styles.bigTo}>{time.toText}</span>
        </p>
      )}
      {hasChips && (
        <div className={styles.timeChips}>
          <DeltaChipView delta={time.delta} />
          {time.status !== null && (
            <span className={`${card.chip} ${card.chipSmall} ${card[time.status.tone]}`}>
              {time.status.text}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

// ── 군말 ──

function FillerTile({ filler, fromNo, toNo }: { filler: FillerCompare } & RoundNos) {
  return (
    <div className={card.tile}>
      <div className={card.tileHead}>
        <h3 className={card.tileTitle}>군말</h3>
        <DeltaChipView delta={filler.delta} />
      </div>
      <p className={styles.big}>
        <span className={styles.bigFrom}>{filler.from ?? NO_VALUE}회</span>
        <span className={styles.bigArrow}>→</span>
        <span className={styles.bigTo}>{filler.to ?? NO_VALUE}회</span>
      </p>
      {filler.words.length > 0 && (
        <>
          <p className={styles.caption}>자주 나온 말</p>
          <ul className={styles.words}>
            {filler.words.map((word) => (
              <li key={word.word} className={styles.word}>
                <span className={styles.wordText}>“{word.word}”</span>
                <span className={styles.wordBars}>
                  <span className={styles.wordBar}>
                    <span
                      className={styles.barFrom}
                      style={{ '--w': word.fromWidth / 100 } as CSSProperties}
                    />
                    <span className={styles.countFrom}>{word.from ?? NO_VALUE}회</span>
                  </span>
                  <span className={styles.wordBar}>
                    <span
                      className={styles.barTo}
                      style={{ '--w': word.toWidth / 100 } as CSSProperties}
                    />
                    <span className={styles.countTo}>{word.to ?? NO_VALUE}회</span>
                  </span>
                </span>
              </li>
            ))}
          </ul>
          <p className={styles.legend}>
            회색 {fromNo}회차 · 진한 색 {toNo}회차
          </p>
        </>
      )}
    </div>
  );
}

// ── 시선 유지 ──

const DONUT_SIZE = 104;
const DONUT_STROKE = 11.44;
const DONUT_RADIUS = (DONUT_SIZE - DONUT_STROKE) / 2;
const DONUT_LENGTH = 2 * Math.PI * DONUT_RADIUS; // 원 둘레 = 다 찬 고리 길이

function GazeTile({ gaze, fromNo, toNo }: { gaze: GazeCompare } & RoundNos) {
  return (
    <div className={card.tile}>
      <div className={card.tileHead}>
        <h3 className={card.tileTitle}>시선 유지</h3>
        <DeltaChipView delta={gaze.delta} />
      </div>
      <p className={styles.gazeHint}>발표 시간 중 화면(청중)을 본 비율</p>
      <div className={styles.donuts}>
        <Donut percent={gaze.from} label={`${fromNo}회차`} />
        <Donut percent={gaze.to} label={`${toNo}회차`} current />
      </div>
      <p className={styles.goal}>
        {gaze.targetText}
        {gaze.goal !== null && (
          <span className={`${card.chip} ${card.chipSmall} ${card[gaze.goal.tone]}`}>
            {gaze.goal.text}
          </span>
        )}
      </p>
    </div>
  );
}

function Donut({
  percent,
  label,
  current = false,
}: {
  percent: number | null; // 못 잰 회차는 null → 빈 고리와 '–'
  label: string;
  current?: boolean;
}) {
  // 고리를 값만큼만 그림: 선을 "값 길이만큼 그리고 나머지는 비움"으로 끊어서 표현 (strokeDasharray)
  const filled = (DONUT_LENGTH * (percent ?? 0)) / 100;
  const center = DONUT_SIZE / 2;
  return (
    <div className={`${styles.donut} ${current ? styles.donutCurrent : ''}`}>
      <div className={styles.donutRing}>
        <svg
          width={DONUT_SIZE}
          height={DONUT_SIZE}
          viewBox={`0 0 ${DONUT_SIZE} ${DONUT_SIZE}`}
          aria-hidden="true"
        >
          <circle
            className={styles.donutTrack}
            cx={center}
            cy={center}
            r={DONUT_RADIUS}
            strokeWidth={DONUT_STROKE}
          />
          {/* 12시에서 시작해 시계 방향으로 차도록 -90도 돌림 */}
          {percent !== null && (
            <circle
              className={styles.donutValue}
              cx={center}
              cy={center}
              r={DONUT_RADIUS}
              strokeWidth={DONUT_STROKE}
              strokeDasharray={`${filled} ${DONUT_LENGTH}`}
              transform={`rotate(-90 ${center} ${center})`}
            />
          )}
        </svg>
        <span className={styles.donutText}>{percent === null ? NO_VALUE : `${percent}%`}</span>
      </div>
      <span className={styles.donutLabel}>{label}</span>
    </div>
  );
}

// ── 핵심 키워드 ──

function Mark({ delivered }: { delivered: boolean | null }) {
  if (delivered === null) return <span className={styles.mark}>–</span>;
  return (
    <span
      className={`${styles.mark} ${delivered ? styles.markYes : styles.markNo}`}
      aria-label={delivered ? '전달함' : '빠뜨림'}
    >
      {delivered ? '✓' : '✕'}
    </span>
  );
}

// keyword가 null(두 회차 다 키워드 없이 분석)이거나 줄이 없으면 칸은 두고 없다는 한 줄만
function KeywordTile({ keyword, fromNo, toNo }: { keyword: KeywordCompare | null } & RoundNos) {
  if (keyword === null || keyword.rows.length === 0) {
    return (
      <div className={card.tile}>
        <div className={card.tileHead}>
          <h3 className={card.tileTitle}>핵심 키워드</h3>
        </div>
        <p className={styles.empty}>비교할 핵심 키워드가 없어요</p>
      </div>
    );
  }
  return (
    <div className={card.tile}>
      <div className={card.tileHead}>
        <h3 className={card.tileTitle}>핵심 키워드</h3>
        <DeltaChipView delta={keyword.delta} />
      </div>
      <div className={styles.keywordCols}>
        <span className={styles.keywordCol}>{fromNo}회차</span>
        <span className={styles.keywordCol}>{toNo}회차</span>
      </div>
      {/* 키워드가 많으면 이 칸 안에서만 스크롤 */}
      <ul className={styles.keywords}>
        {keyword.rows.map((row) => (
          // 뒤 회차에서도 빠뜨린 키워드는 빨갛게
          <li
            key={row.text}
            className={`${styles.keyword} ${row.to === false ? styles.keywordMissed : ''}`}
          >
            <span className={styles.keywordText}>{row.text}</span>
            <Mark delivered={row.from} />
            <Mark delivered={row.to} />
          </li>
        ))}
      </ul>
      <div className={styles.keywordTotal}>
        <span className={styles.keywordTotalLabel}>전달</span>
        <span className={styles.keywordCount}>{keyword.fromText}</span>
        <span className={styles.keywordCount}>{keyword.toText}</span>
      </div>
    </div>
  );
}
