// pages/Report/components/CoachingCards.tsx — 리포트 첫 화면: 이번 회차에서 고칠 것 (W-F2, 작업 명세 F3, 시안 B)
// 흰 카드 한 장 안에 '가장 먼저' 하나를 크게(진한 청록), 나머지(최대 둘)는 오른쪽에 작게 (12/3 인서 님: 시니컬하고 직설적으로)
//   큰 칸: 가장 먼저 · 꼭 전할 문장 또는 무엇 · 직설 한 줄 · 고른 목표 결과 · 엔진이 본 것 · ▶ 장·시각 듣기 · 이 문장 다시 말하기
//   작은 칸: 문장 또는 무엇 · 직설 한 줄 · ▶ 장·시각 · 이 문장 다시 말하기
// 메시지 ID(M1)·엔진 용어(측정/관찰)·단서 개수는 쓰지 않음. 직설 문구는 장면 종류별 규칙(coachingRules), LLM 안 씀
import { useId } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import { formatClock } from '@/utils/duration';
import { type CoachingCard, coachingCards } from '../coachingRules';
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
  const [first, ...rest] = screen.cards;

  return (
    <section className={styles.card} aria-labelledby={titleId}>
      <header className={styles.head}>
        <h2 id={titleId} className={styles.title}>
          이번 회차에서 고칠 것
        </h2>
        {screen.headline !== null && <p className={styles.headline}>{screen.headline}</p>}
      </header>
      {first === undefined ? (
        <p className={styles.empty}>이번 회차에서 짚을 장면을 찾지 못했어요.</p>
      ) : (
        <div className={`${styles.row} ${rest.length === 0 ? styles.single : ''}`}>
          <FirstFix card={first} canSeek={canSeek} onSeek={onSeek} onPractice={onPractice} />
          {rest.length > 0 && (
            <ol className={styles.rest}>
              {rest.map((card) => (
                <SmallFix
                  key={card.key}
                  card={card}
                  canSeek={canSeek}
                  onSeek={onSeek}
                  onPractice={onPractice}
                />
              ))}
            </ol>
          )}
        </div>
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

// '7장 · 02:41' — 장을 모르면 시각만, 시각이 없으면 장만
function whereOf(card: CoachingCard): string {
  return [
    card.slideNo === null ? null : `${card.slideNo}장`,
    card.t0 === null ? null : formatClock(Math.round(card.t0)),
  ]
    .filter((part) => part !== null)
    .join(' · ');
}

function leadOf(card: CoachingCard): string {
  return card.messageText === null ? card.label : `“${card.messageText}”`;
}

interface FixProps {
  card: CoachingCard;
  canSeek: boolean;
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null;
}

// 가장 먼저 — 크게
function FirstFix({ card, canSeek, onSeek, onPractice }: FixProps) {
  const where = whereOf(card);
  const { t0, messageId } = card;
  return (
    <article className={styles.first}>
      <p className={styles.eyebrow}>가장 먼저{where !== '' && ` · ${where}`}</p>
      <h3 className={styles.firstLead}>{leadOf(card)}</h3>
      <p className={styles.blunt}>{card.blunt}</p>
      {card.planVerdict !== null && <p className={styles.verdict}>{card.planVerdict}</p>}
      {card.next !== null && <p className={styles.firstNext}>다음엔 {card.next}</p>}
      {(t0 !== null || (messageId !== null && onPractice !== null)) && (
        <div className={styles.actions}>
          {t0 !== null && canSeek && (
            <button type="button" className={styles.listen} onClick={() => onSeek(t0)}>
              ▶ {where} 듣기
            </button>
          )}
          {messageId !== null && onPractice !== null && (
            <button type="button" className={styles.again} onClick={() => onPractice(messageId)}>
              이 문장 다시 말하기
            </button>
          )}
        </div>
      )}
      {card.confidence !== null && <p className={styles.firstMuted}>{card.confidence}</p>}
    </article>
  );
}

// 나머지 — 작게
function SmallFix({ card, canSeek, onSeek, onPractice }: FixProps) {
  const where = whereOf(card);
  const { t0, messageId } = card;
  return (
    <li className={styles.small}>
      <p className={styles.smallLead}>{leadOf(card)}</p>
      <p className={styles.smallBlunt}>{card.blunt}</p>
      {card.planVerdict !== null && <p className={styles.smallVerdict}>{card.planVerdict}</p>}
      <div className={styles.smallFoot}>
        {where !== '' &&
          (t0 !== null && canSeek ? (
            <button type="button" className={styles.where} onClick={() => onSeek(t0)}>
              ▶ {where}
            </button>
          ) : (
            <span className={styles.whereText}>{where}</span>
          ))}
        {messageId !== null && onPractice !== null && (
          <button type="button" className={styles.link} onClick={() => onPractice(messageId)}>
            이 문장 다시 말하기
          </button>
        )}
      </div>
    </li>
  );
}
