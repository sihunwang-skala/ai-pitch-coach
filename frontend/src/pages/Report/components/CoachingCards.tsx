// pages/Report/components/CoachingCards.tsx — 리포트 첫 화면: 이번 회차에서 고칠 것 (W-F2, 작업 명세 F3)
// 흰 카드 한 장 안에 최대 세 줄의 할 일 목록 (12/3 인서 님 피드백: 상자를 겹치지 말고 짧게, 문제 구간 목록과 겹치지 않게)
//   줄 = 꼭 전할 문장(따옴표) 또는 무엇 · 고른 목표 결과 칩 / 엔진이 본 것(회색) / 다음엔 어떻게
//        오른쪽: '7장 · 02:41'(누르면 그 장면부터 재생) · 확실도 · 이 문장 다시 말하기
// 메시지 ID(M1)·엔진 용어(측정/관찰)·총점·단서 개수는 여기 쓰지 않음
import { useId } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import { formatClock } from '@/utils/duration';
import { type CoachingCard, coachingCards, observationText } from '../coachingRules';
import type { ReportWithScenes } from '../sceneTypes';
import styles from './CoachingCards.module.css';

interface CoachingCardsProps {
  report: ReportWithScenes;
  canSeek: boolean; // 영상이 있고 보여 주는 중이면 true → 장·시각을 누르면 그 장면부터 재생
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null; // 내보내기 문서에서는 null (버튼 없음)
}

export function CoachingCards({ report, canSeek, onSeek, onPractice }: CoachingCardsProps) {
  const titleId = useId();
  const screen = coachingCards(report);

  return (
    <section className={styles.card} aria-labelledby={titleId}>
      <header className={styles.head}>
        <h2 id={titleId} className={styles.title}>
          이번 회차에서 고칠 것
        </h2>
        {screen.cards.length > 0 && <span className={styles.count}>{screen.cards.length}가지</span>}
      </header>
      {screen.headline !== null && <p className={styles.headline}>{screen.headline}</p>}
      {screen.cards.length === 0 ? (
        <p className={styles.empty}>이번 회차에서 짚을 장면을 찾지 못했어요.</p>
      ) : (
        <ol className={styles.list}>
          {screen.cards.map((card, index) => (
            <FixRow
              key={card.key}
              card={card}
              order={index + 1}
              canSeek={canSeek}
              onSeek={onSeek}
              onPractice={onPractice}
            />
          ))}
        </ol>
      )}
      {screen.holds.length > 0 && (
        <ul className={styles.holds} aria-label="측정 보류">
          {screen.holds.map((hold) => (
            <li key={hold} className={styles.hold}>
              <span className={`${shared.chip} ${shared.neutral}`}>측정 보류</span>
              {hold}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// 결과 칩의 색 — 목표대로 했으면 초록, 안 보였으면 주황, 판단 보류는 회색
const RESULT_TONE = { OBSERVED: 'good', NOT_OBSERVED: 'warn', UNAVAILABLE: 'neutral' } as const;

function FixRow({
  card,
  order,
  canSeek,
  onSeek,
  onPractice,
}: {
  card: CoachingCard;
  order: number;
  canSeek: boolean;
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null;
}) {
  const { messageId } = card;
  // 장·시각 '7장 · 02:41' — 장을 모르면 시각만, 시각이 없으면 장만
  const where = [
    card.slideNo === null ? null : `${card.slideNo}장`,
    card.t0 === null ? null : formatClock(Math.round(card.t0)),
  ]
    .filter((part) => part !== null)
    .join(' · ');
  const t0 = card.t0;

  return (
    <li className={styles.row}>
      <span className={styles.order} aria-hidden="true">
        {order}
      </span>
      <div className={styles.body}>
        <p className={styles.lead}>
          {card.messageText === null ? card.label : `“${card.messageText}”`}
          {card.observation !== null && (
            <span className={`${shared.chip} ${shared[RESULT_TONE[card.observation.status]]}`}>
              {observationText(card.observation)}
            </span>
          )}
        </p>
        {card.what !== '' && <p className={styles.what}>{card.what}</p>}
        {card.plan !== null && (
          <p className={styles.next}>
            <span className={styles.nextLabel}>고른 목표</span>
            {card.plan.instruction}
          </p>
        )}
        {card.next !== null && (
          <p className={styles.next}>
            <span className={styles.nextLabel}>다음엔</span>
            {card.next}
          </p>
        )}
      </div>
      <div className={styles.side}>
        {where !== '' &&
          (t0 !== null && canSeek ? (
            <button type="button" className={styles.where} onClick={() => onSeek(t0)}>
              ▶ {where}
            </button>
          ) : (
            <span className={styles.whereText}>{where}</span>
          ))}
        {card.confidence !== null && <span className={styles.muted}>{card.confidence}</span>}
        {messageId !== null && onPractice !== null && (
          <button type="button" className={styles.practice} onClick={() => onPractice(messageId)}>
            이 문장 다시 말하기
          </button>
        )}
      </div>
    </li>
  );
}
