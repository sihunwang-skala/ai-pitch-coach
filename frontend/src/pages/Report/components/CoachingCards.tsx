// pages/Report/components/CoachingCards.tsx — 리포트 첫 화면: 이번 회차에서 고칠 것 최대 세 장 (W-F2, 작업 명세 F3)
// 모양은 아래 근거 카드 셋(EvidenceCards)·문제 구간 목록과 같게 (12/3 인서 님 피드백)
//   색 막대 · 제목 'N장 · 무엇' · 엔진이 본 것(회색) · 상자[메시지 인용 · 내가 고른 목표와 결과 칩 · → 다음 연습 · ▶ 장면 보기]
//   · 확실도 · 이 문장 다시 말하기
// 메시지 ID(M1)·엔진 용어(측정/관찰)·총점·단서 개수는 여기 쓰지 않음 — 점수는 접힌 상세(ReportDetail)에서
import { useId } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import { type CoachingCard, coachingCards, observationText } from '../coachingRules';
import type { ReportWithScenes } from '../sceneTypes';
import { SeekButton } from './EvidenceCards';
import styles from './CoachingCards.module.css';

interface CoachingCardsProps {
  report: ReportWithScenes;
  canSeek: boolean; // 영상이 있고 보여 주는 중이면 true → '장면 보기'를 누르면 그 시각부터 재생
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null; // 내보내기 문서에서는 null (버튼 없음)
}

export function CoachingCards({ report, canSeek, onSeek, onPractice }: CoachingCardsProps) {
  const titleId = useId();
  const screen = coachingCards(report);

  return (
    <section className={styles.section} aria-labelledby={titleId}>
      <header className={styles.head}>
        <h2 id={titleId} className={styles.heading}>
          이번 회차에서 고칠 것
        </h2>
        {screen.headline !== null && <p className={styles.headline}>{screen.headline}</p>}
      </header>
      {screen.cards.length === 0 ? (
        <p className={`${styles.card} ${styles.empty}`}>이번 회차에서 짚을 장면을 찾지 못했어요.</p>
      ) : (
        <ol className={styles.row}>
          {screen.cards.map((card) => (
            <CoachingCardItem
              key={card.key}
              card={card}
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

// 색 막대 — 고른 목표는 청록, 요약 규칙의 빨간 줄은 빨강, 그 밖의 고칠 장면은 주황
function accentOf(card: CoachingCard): string {
  if (card.source === 'plan') return styles.accentPrimary;
  if (card.tone === 'bad') return styles.accentDanger;
  return styles.accentWarn;
}

function CoachingCardItem({
  card,
  canSeek,
  onSeek,
  onPractice,
}: {
  card: CoachingCard;
  canSeek: boolean;
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null;
}) {
  const { messageId } = card;
  return (
    <li className={styles.card}>
      <span className={`${styles.accent} ${accentOf(card)}`} aria-hidden="true" />
      <h3 className={styles.title}>{card.title}</h3>
      {card.what !== '' && <p className={styles.sub}>{card.what}</p>}
      {/* 근거 카드(빠뜨린 메시지)처럼 한 상자에: 메시지 인용 · 고른 목표 · → 다음 연습 · ▶ 장면 보기 */}
      <div className={styles.box}>
        {card.messageText !== null && (
          <strong className={styles.quote}>“{card.messageText}”</strong>
        )}
        {card.plan !== null && (
          <PlanBox instruction={card.plan.instruction} observation={card.observation} />
        )}
        {card.next !== null && <span className={styles.next}>→ {card.next}</span>}
        {card.t0 !== null && (
          <SeekButton sec={card.t0} label="장면 보기" canSeek={canSeek} onSeek={onSeek} />
        )}
      </div>
      {(card.confidence !== null || (messageId !== null && onPractice !== null)) && (
        <footer className={styles.foot}>
          {card.confidence !== null && <span className={styles.muted}>{card.confidence}</span>}
          {messageId !== null && onPractice !== null && (
            <button type="button" className={styles.practice} onClick={() => onPractice(messageId)}>
              이 문장 다시 말하기
            </button>
          )}
        </footer>
      )}
    </li>
  );
}

// 결과 칩의 색 — 목표대로 했으면 초록, 안 보였으면 주황, 판단 보류는 회색
const RESULT_TONE = { OBSERVED: 'good', NOT_OBSERVED: 'warn', UNAVAILABLE: 'neutral' } as const;

// 내가 고른 목표와 그 결과 — 카드와 상세의 메시지 목록이 같이 씀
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
        <span className={styles.planLabel}>내가 고른 목표</span>
        {instruction}
      </p>
      {observation !== null && (
        <span className={`${shared.chip} ${shared[RESULT_TONE[observation.status]]}`}>
          {observationText(observation)}
        </span>
      )}
    </div>
  );
}
