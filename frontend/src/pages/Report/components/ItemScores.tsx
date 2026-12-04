// pages/Report/components/ItemScores.tsx — 항목별 점수와 근거 (피그마 v5 '항목별 점수 · 접힘/펼침')
// 접힘: 한 줄에 항목 이름 + 100점 칩. 누르면 펼침: 항목 카드(점수 · 막대 · 상태 칩 · 잰 지표 · AI 코치 한마디 · 못 잰 지표)
// 펼친 아래: 근거 카드 셋(빠뜨린 메시지 · 숫자 대조 · 내 말버릇, EvidenceCards)
import { useId, useState } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ReportEvidence, ReportItem, ReportScore } from '@/types/api';
import { usesFiveItemTotal, itemNote, pickItemStatus, type ItemTone } from '../reportRules';
import { EvidenceCards } from './EvidenceCards';
import styles from './ItemScores.module.css';

interface ItemScoresProps {
  items: ReportItem[]; // 서버가 정한 순서 (발화 속도 → 전달력 → 시선·안정감 → 톤앤매너 → 구성·메시지)
  score: ReportScore;
  rubricVersion: string | null;
  evidence: ReportEvidence; // 펼친 아래 근거 카드 셋
  canSeek: boolean; // 영상이 있고 보여 주는 중이면 true → 근거 카드의 시각 버튼을 누를 수 있음
  onSeek: (sec: number) => void;
  // 펼친 아래 근거 카드 셋까지 그릴지. 리포트 상세(ReportDetail)는 근거 카드를 따로 아래에 보여 줘서 false (W-F2)
  withEvidence?: boolean;
  // false면 여닫는 버튼 없이 처음부터 펼친 채 — 리포트 상세를 펼치면 바로 항목 카드가 보이게 (12/4 인서 님)
  collapsible?: boolean;
}

// 상태 → 칩 색 (발표 리허설 화면과 같은 칩)
const CHIP_TONE: Record<ItemTone, string> = {
  warn: shared.warn,
  good: shared.good,
  partial: shared.neutral,
  reference: shared.neutral,
  none: shared.neutral,
};

// 접힘·펼침 모두 같은 머리 버튼 하나로 여닫음 → 누른 뒤에도 포커스가 그 버튼에 남음 (인서 님 #105 리뷰 1번)
// 버튼은 h2 안에 둠 (h2 안에 버튼, 버튼 안에는 글자만 — 버튼 안에 제목 태그를 넣으면 안 됨)
export function ItemScores({
  items,
  score,
  rubricVersion,
  evidence,
  canSeek,
  onSeek,
  withEvidence = true,
  collapsible = true,
}: ItemScoresProps) {
  const [opened, setIsOpen] = useState(false);
  const isOpen = opened || !collapsible;
  const panelId = useId();

  return (
    <section className={`${styles.card} ${isOpen ? styles.open : ''}`}>
      {!collapsible && (
        <h2 className={styles.heading}>
          <span className={`${styles.header} ${styles.static}`}>
            <span className={styles.title}>
              항목별 점수
              {score.total100 !== null &&
                !usesFiveItemTotal(rubricVersion) &&
                ' · 말하기와 참고 지표'}
            </span>
          </span>
        </h2>
      )}
      {collapsible && (
        <h2 className={styles.heading}>
          <button
            type="button"
            className={styles.header}
            aria-expanded={isOpen}
            aria-controls={panelId}
            onClick={() => setIsOpen((open) => !open)}
          >
            <span className={styles.title}>
              {withEvidence ? '항목별 점수와 근거' : '항목별 점수'}
              {isOpen &&
                score.total100 !== null &&
                !usesFiveItemTotal(rubricVersion) &&
                ' · 말하기와 참고 지표'}
            </span>
            {/* 접혔을 때만: 항목 이름 + 100점 칩 */}
            {!isOpen && (
              <span className={styles.pills}>
                {items.map((item) => (
                  <span
                    key={item.key}
                    className={`${styles.pill} ${styles[pickItemStatus(item).tone]}`}
                  >
                    <span className={styles.pillLabel}>{item.label}</span>
                    <span className={styles.pillScore}>
                      {item.inTotal ? (item.score100 ?? '–') : '참고용'}
                    </span>
                  </span>
                ))}
              </span>
            )}
            <span className={styles.toggle}>
              {isOpen ? '접기 ⌃' : withEvidence ? '근거 펼쳐 보기 ⌄' : '펼쳐 보기 ⌄'}
            </span>
          </button>
        </h2>
      )}
      {/* 접혀 있어도 자리는 두고 hidden으로 숨김 → aria-controls가 늘 이 칸을 가리킴 */}
      <div id={panelId} className={styles.panel} hidden={!isOpen}>
        <ul className={styles.tiles}>
          {items.map((item) => (
            <ItemTile key={item.key} item={item} />
          ))}
        </ul>
        <p className={styles.footnote}>
          {usesFiveItemTotal(rubricVersion)
            ? '다섯 항목 중 측정한 항목을 같은 비중으로 평균해 발표 종합점수를 계산해요(5개면 각 20%). 3개 미만이면 종합점수를 보류해요.'
            : '점수는 100점 기준이에요. 측정하지 못한 항목은 0점으로 치지 않고 총점에서 빼요.'}
        </p>
        {withEvidence && (
          <>
            <hr className={styles.divider} />
            <h3 className={styles.subheading}>근거 · 빠뜨린 메시지 · 숫자 대조 · 내 말버릇</h3>
            <EvidenceCards evidence={evidence} canSeek={canSeek} onSeek={onSeek} />
          </>
        )}
      </div>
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
        {item.metrics.length + item.unmeasured.length > 0 && (
          <p className={styles.note}>
            세부 지표 {item.metrics.length + item.unmeasured.length}개 중 {item.metrics.length}개
            측정
          </p>
        )}
        {item.metrics.length > 0 && (
          <dl className={styles.metrics}>
            {/* 지표 이름(metric)은 null일 수 있어서 순서를 붙여 겹치지 않게 (인서 님 #105 리뷰 3번) */}
            {item.metrics.map((metric, index) => (
              <div key={`${index}-${metric.metric ?? ''}`} className={styles.metric}>
                <dt className={styles.metricLabel}>
                  {metric.metric === 'clarity'
                    ? '전사 인식 신뢰도'
                    : metric.metric === 'gaze_front_ratio'
                      ? '카메라 기준 정면 추정 비율'
                      : metric.label}
                </dt>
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
