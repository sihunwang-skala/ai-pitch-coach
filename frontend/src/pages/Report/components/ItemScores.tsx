// pages/Report/components/ItemScores.tsx — 항목별 점수와 근거 (피그마 v5 '항목별 점수 · 접힘/펼침')
// 접힘: 한 줄에 항목 이름 + 100점 칩. 누르면 펼침: 항목 카드(점수 · 막대 · 상태 칩 · 잰 지표 · AI 코치 한마디)
// 펼친 카드 아래의 빠뜨린 메시지 · 숫자 대조 · 내 말버릇은 다음 단계 (엔진 칸 확인 뒤)
import { useId, useState } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ReportItem, ReportScore } from '@/types/api';
import { itemNote, pickItemStatus, type ItemTone } from '../reportRules';
import styles from './ItemScores.module.css';

interface ItemScoresProps {
  items: ReportItem[]; // 서버가 정한 순서 (발화 속도 → 전달력 → 시선·안정감 → 톤앤매너 → 구성·메시지)
  score: ReportScore;
}

// 상태 → 칩 색 (발표 리허설 화면과 같은 칩)
const CHIP_TONE: Record<ItemTone, string> = {
  warn: shared.warn,
  good: shared.good,
  test: shared.neutral,
  none: shared.neutral,
};

export function ItemScores({ items, score }: ItemScoresProps) {
  const [isOpen, setIsOpen] = useState(false);
  const panelId = useId();

  if (!isOpen) {
    return (
      <button
        type="button"
        className={`${styles.card} ${styles.collapsed}`}
        aria-expanded={false}
        onClick={() => setIsOpen(true)}
      >
        <span className={styles.title}>항목별 점수와 근거</span>
        <span className={styles.pills}>
          {items.map((item) => (
            <span key={item.key} className={`${styles.pill} ${styles[pickItemStatus(item).tone]}`}>
              <span className={styles.pillLabel}>{item.label}</span>
              <span className={styles.pillScore}>{item.score100 ?? '–'}</span>
            </span>
          ))}
        </span>
        <span className={styles.toggle}>근거 펼쳐 보기 ⌄</span>
      </button>
    );
  }

  return (
    <section id={panelId} className={`${styles.card} ${styles.open}`}>
      <header className={styles.head}>
        <h2 className={styles.title}>
          항목별 점수와 근거
          {score.total100 !== null && ` · ${score.total100}점은 이렇게 나왔어요`}
        </h2>
        <button
          type="button"
          className={styles.toggle}
          aria-expanded={true}
          aria-controls={panelId}
          onClick={() => setIsOpen(false)}
        >
          접기 ⌃
        </button>
      </header>
      <ul className={styles.tiles}>
        {items.map((item) => (
          <ItemTile key={item.key} item={item} />
        ))}
      </ul>
      <p className={styles.footnote}>
        점수는 100점 기준이에요. 측정하지 못한 항목은 0점으로 치지 않고 총점에서 빼요.
      </p>
    </section>
  );
}

function ItemTile({ item }: { item: ReportItem }) {
  const status = pickItemStatus(item);
  const note = itemNote(item);

  return (
    <li className={`${styles.tile} ${styles[status.tone]}`}>
      <p className={styles.tileLabel}>{item.label}</p>
      <p className={styles.score}>
        <span className={styles.scoreNumber}>{item.score100 ?? '–'}</span>
        {item.score100 !== null && <span className={styles.scoreMax}>/ 100</span>}
      </p>
      <div className={styles.bar} aria-hidden="true">
        {item.score100 !== null && (
          <div className={styles.barFill} style={{ width: `${item.score100}%` }} />
        )}
      </div>
      <span className={`${shared.chip} ${CHIP_TONE[status.tone]}`}>{status.chip}</span>
      <div className={styles.evidence}>
        {item.metrics.length > 0 && (
          <dl className={styles.metrics}>
            {item.metrics.map((metric) => (
              <div key={metric.metric ?? metric.label} className={styles.metric}>
                <dt className={styles.metricLabel}>{metric.label}</dt>
                <dd
                  className={`${styles.metricValue} ${metric.inRange ? '' : styles.metricOutside}`}
                >
                  {metric.valueText ?? '–'}
                </dd>
                {metric.target !== null && <dd className={styles.metricTarget}>{metric.target}</dd>}
              </div>
            ))}
          </dl>
        )}
        {note !== null && <p className={styles.note}>{note}</p>}
      </div>
    </li>
  );
}
