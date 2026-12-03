// pages/Report/components/CoachingCards.tsx — 리포트 첫 화면: 고칠 것 최대 세 장 (W-F2, 작업 명세 F3)
// 카드마다 무엇 · 언제 · 다음 행동. 사전 코칭에서 고른 목표가 있으면 그 목표와 관측을 같이
// 메시지가 있는 카드는 '이 문장 다시 말하기'로 그 메시지의 재연습을 엶 (상세의 메시지 목록과 같은 messageId)
// 총점·단서 개수는 여기 쓰지 않음 — 점수는 접힌 상세(ReportDetail)에서
import { useId } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import { formatClock } from '@/utils/duration';
import { type CoachingCard, coachingCards, observationText } from '../coachingRules';
import type { ReportWithScenes } from '../sceneTypes';
import styles from './CoachingCards.module.css';

interface CoachingCardsProps {
  report: ReportWithScenes;
  canSeek: boolean; // 영상이 있고 보여 주는 중이면 true → '언제'를 누르면 그 시각부터 재생
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null; // 내보내기 문서에서는 null (버튼 없음)
}

export function CoachingCards({ report, canSeek, onSeek, onPractice }: CoachingCardsProps) {
  const titleId = useId();
  const screen = coachingCards(report);

  return (
    <section className={styles.box} aria-labelledby={titleId}>
      <h2 id={titleId} className={styles.title}>
        이번 회차에서 고칠 것
      </h2>
      {screen.headline !== null && <p className={styles.headline}>{screen.headline}</p>}
      {screen.cards.length === 0 ? (
        <p className={styles.empty}>이번 회차에서 짚을 장면을 찾지 못했어요.</p>
      ) : (
        <ol className={styles.cards}>
          {screen.cards.map((card, index) => (
            <CoachingCardItem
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

function CoachingCardItem({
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
  return (
    <li className={styles.card}>
      <div className={styles.cardHead}>
        <span className={styles.order} aria-hidden="true">
          {order}
        </span>
        {card.tag !== null && (
          <span className={`${shared.chip} ${shared[card.tone ?? 'neutral']}`}>{card.tag}</span>
        )}
        {card.evidenceLevel !== null && (
          <span className={`${shared.chip} ${shared.neutral}`}>{card.evidenceLevel}</span>
        )}
        {card.confidenceBadge !== null && (
          <span className={styles.badge}>{card.confidenceBadge}</span>
        )}
      </div>
      {messageId !== null && (
        <p className={styles.message}>
          <span className={styles.messageId}>{messageId}</span>
          {card.messageText ?? '메시지 글을 찾지 못했어요'}
        </p>
      )}
      <dl className={styles.rows}>
        <div className={styles.row}>
          <dt className={styles.label}>무엇</dt>
          <dd className={styles.value}>{card.what}</dd>
        </div>
        {/* 요약 규칙 카드는 구간이 없어서 '언제' 줄을 뺌. 목표 카드의 시각이 없으면 없다고만 (만들지 않음) */}
        {card.source !== 'summary' && (
          <div className={styles.row}>
            <dt className={styles.label}>언제</dt>
            <dd className={styles.value}>
              {card.t0 === null ? (
                <span className={styles.sub}>시각을 찾지 못했어요</span>
              ) : (
                <SpanButton t0={card.t0} t1={card.t1} canSeek={canSeek} onSeek={onSeek} />
              )}
            </dd>
          </div>
        )}
        {card.next !== null && (
          <div className={styles.row}>
            <dt className={styles.label}>다음 행동</dt>
            <dd className={`${styles.value} ${styles.next}`}>{card.next}</dd>
          </div>
        )}
      </dl>
      {card.plan !== null && (
        <PlanBox instruction={card.plan.instruction} observation={card.observation} />
      )}
      {messageId !== null && onPractice !== null && (
        <button type="button" className={styles.practice} onClick={() => onPractice(messageId)}>
          이 문장 다시 말하기
        </button>
      )}
    </li>
  );
}

// 고른 목표와 그 관측 — 카드와 상세의 메시지 목록이 같이 씀
export function PlanBox({
  instruction,
  observation,
}: {
  instruction: string;
  observation: CoachingCard['observation'];
}) {
  return (
    <div className={styles.plan}>
      <p className={styles.planHead}>
        <span className={styles.planLabel}>고른 목표</span>
        {instruction}
      </p>
      {observation !== null && (
        <p
          className={`${styles.planResult} ${
            observation.status === 'OBSERVED'
              ? styles.observed
              : observation.status === 'NOT_OBSERVED'
                ? styles.notObserved
                : styles.unavailable
          }`}
        >
          {observationText(observation)}
        </p>
      )}
    </div>
  );
}

// 구간 시각 — 누르면 그 시각부터 영상(원음) 재생. 영상이 없으면 글자만
export function SpanButton({
  t0,
  t1,
  canSeek,
  onSeek,
}: {
  t0: number;
  t1: number | null;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  const text =
    t1 === null
      ? formatClock(Math.round(t0))
      : `${formatClock(Math.round(t0))} ~ ${formatClock(Math.round(t1))}`;
  if (!canSeek) return <span className={styles.time}>{text}</span>;
  return (
    <button
      type="button"
      className={styles.seek}
      onClick={() => onSeek(t0)}
      aria-label={`${text} 장면 재생`}
    >
      ▶ {text}
    </button>
  );
}
