// pages/Report/components/CoachingCards.tsx — 리포트 첫 화면: 이번 회차에서 고칠 것 (W-F2, 작업 명세 F3)
// 12/3 인서 님 참고 화면 그대로: 흰 카드 머리(제목 · 다시 연습하기) + 얇은 세로선으로 나눈 세 칸
//   칸 = 아이콘 · 분류(핵심 문장·발표 톤·군말 …) · 시각 / 굵은 행동 제목 / 회색 한 문장 / (고른 목표 결과)
//        / 엔진이 본 것 · 확실도(작은 회색 글씨) / 구간 듣기 >
//   가장 먼저 고칠 첫 칸만 왼쪽에 굵은 청록 선. '다시 연습하기'는 첫 칸 문장을 다시 말하기(W-F4)로 엶
// 맨 왼쪽 칸은 이번 발표 점수 (회차별 종합 점수 카드를 지우고 여기로 합침, 12/4 QA 24번 인서 님)
// 메시지 ID(M1)·엔진 용어(측정/관찰)·단서 개수는 쓰지 않음. 제목·분류는 장면 종류별 규칙(coachingRules), LLM 안 씀
import { useId, type ReactNode } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import { formatClock } from '@/utils/duration';
import { type CoachingCard, type CoachingIcon, coachingCards } from '../coachingRules';
import type { ReportWithScenes } from '../sceneTypes';
import { ScoreSummary } from './ScoreSummary';
import styles from './CoachingCards.module.css';

interface CoachingCardsProps {
  report: ReportWithScenes;
  canSeek: boolean; // 영상이 있고 보여 주는 중이면 true → '구간 듣기'를 누르면 그 장면부터 재생
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null; // 내보내기 문서에서는 null (버튼 없음)
}

export function CoachingCards({ report, canSeek, onSeek, onPractice }: CoachingCardsProps) {
  const titleId = useId();
  const screen = coachingCards(report);
  const firstMessage = screen.cards[0]?.messageId ?? null;

  return (
    <section className={styles.card} aria-labelledby={titleId}>
      <header className={styles.head}>
        <h2 id={titleId} className={styles.title}>
          이번 회차에서 고칠 것
        </h2>
        {firstMessage !== null && onPractice !== null && (
          <button type="button" className={styles.again} onClick={() => onPractice(firstMessage)}>
            다시 연습하기
          </button>
        )}
      </header>
      <div className={styles.body}>
        <ScoreSummary
          score={report.score}
          items={report.items}
          rubricVersion={report.header.rubricVersion}
          holdMessage={report.header.scoreHoldMessage}
        />
        {screen.cards.length === 0 ? (
          <p className={styles.empty}>이번 회차에서 짚을 장면을 찾지 못했어요.</p>
        ) : (
          <ol className={styles.columns}>
            {screen.cards.map((card, index) => (
              <FixColumn
                key={card.key}
                card={card}
                isFirst={index === 0}
                canSeek={canSeek}
                onSeek={onSeek}
              />
            ))}
          </ol>
        )}
      </div>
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

function FixColumn({
  card,
  isFirst,
  canSeek,
  onSeek,
}: {
  card: CoachingCard;
  isFirst: boolean;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  const { t0 } = card;
  const evidence =
    card.source === 'summary'
      ? ''
      : [card.what, card.confidence].filter((part) => part !== null && part !== '').join(' · ');
  return (
    <li className={`${styles.column} ${isFirst ? styles.first : ''}`}>
      <p className={styles.meta}>
        <Icon name={card.icon} />
        <span className={styles.category}>{card.category}</span>
        {t0 !== null && <span className={styles.time}>{formatClock(Math.round(t0))}</span>}
      </p>
      <h3 className={styles.headline}>{card.headline}</h3>
      <p className={styles.description}>{card.description}</p>
      {card.planNote !== null && <p className={styles.note}>{card.planNote}</p>}
      {/* 엔진이 본 것 · 확실도 — 행동 제목의 근거 (#327 지원 님). 요약 규칙 칸은 설명이 곧 근거라 없음 */}
      {evidence !== '' && <p className={styles.evidence}>{evidence}</p>}
      {t0 !== null && canSeek && (
        <button type="button" className={styles.listen} onClick={() => onSeek(t0)}>
          구간 듣기 <span aria-hidden="true">›</span>
        </button>
      )}
    </li>
  );
}

// 분류 아이콘 — 선 아이콘, 색은 글자색(청록)을 따름
function Icon({ name }: { name: CoachingIcon }) {
  return (
    <svg
      className={styles.icon}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICON_PATHS[name]}
    </svg>
  );
}

const ICON_PATHS: Record<CoachingIcon, ReactNode> = {
  mic: (
    <>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </>
  ),
  bars: <path d="M5 20v-4M10 20v-8M15 20v-11M20 20V5" />,
  pause: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M10 9v6M14 9v6" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  eye: (
    <>
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
  hand: (
    <path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V11m0-1V4.5a1.5 1.5 0 0 1 3 0V11m0-4.5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7h-.5A6.5 6.5 0 0 1 4 14.5V12a1.5 1.5 0 0 1 3 0v1" />
  ),
};
