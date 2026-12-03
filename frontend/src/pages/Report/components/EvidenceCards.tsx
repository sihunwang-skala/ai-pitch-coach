// pages/Report/components/EvidenceCards.tsx — 근거 카드 셋 (피그마 v5 항목별 점수를 펼친 아래 div.row.checks)
// 빠뜨린 메시지 · 숫자 대조 · 내 말버릇. 엔진이 그 칸을 안 만들었으면(메시지·문서를 안 올렸거나 옛 리포트) 카드에 이유를 적음
// 말한 시각이 있는 줄은 누르면 영상이 그 시각부터 재생됨 (영상이 있을 때만)
import { useState, type ReactNode } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ReportEvidence, ReportHabits, ReportMessages, ReportNumbers } from '@/types/api';
import { formatClock } from '@/utils/duration';
import { endingShares, numberKindChip, pickHabitRows } from '../reportRules';
import styles from './EvidenceCards.module.css';

interface EvidenceCardsProps {
  evidence: ReportEvidence;
  canSeek: boolean; // 영상이 있고 보여 주는 중이면 true → 시각 버튼을 누를 수 있음
  onSeek: (sec: number) => void;
}

export function EvidenceCards({ evidence, canSeek, onSeek }: EvidenceCardsProps) {
  return (
    <div className={styles.row}>
      <MessagesCard messages={evidence.messages} canSeek={canSeek} onSeek={onSeek} />
      <NumbersCard numbers={evidence.numbers} canSeek={canSeek} onSeek={onSeek} />
      <HabitsCard habits={evidence.habits} />
    </div>
  );
}

// 카드 틀: 위의 짧은 색 막대 + 제목 + 설명
function Card(props: { accent: string; title: string; sub: string; children: ReactNode }) {
  return (
    <section className={styles.card}>
      <span className={`${styles.accent} ${props.accent}`} aria-hidden="true" />
      <h3 className={styles.title}>{props.title}</h3>
      <p className={styles.sub}>{props.sub}</p>
      {props.children}
    </section>
  );
}

// 시각 버튼 "▶ 장면 보기 · 06:58". 영상이 없으면 글자만
export function SeekButton({
  sec,
  label,
  canSeek,
  onSeek,
}: {
  sec: number;
  label: string;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  const time = formatClock(Math.round(sec));
  if (!canSeek) return <span className={styles.time}>{time}</span>;
  return (
    <button type="button" className={styles.seek} onClick={() => onSeek(sec)}>
      {/* 종이에서는 누를 수 없어서 "▶ 장면 보기 ·"는 빼고 시각만 남김 (@media print) */}
      <span className={styles.seekLabel}>▶ {label} · </span>
      {time}
    </button>
  );
}

// ── 빠뜨린 메시지 ──

function MessagesCard({
  messages,
  canSeek,
  onSeek,
}: {
  messages: ReportMessages | null;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  const [isDeliveredOpen, setIsDeliveredOpen] = useState(false);

  return (
    <Card
      accent={styles.accentDanger}
      title="빠뜨린 메시지"
      sub="자료 올릴 때 직접 적은 메시지 중 말하지 않은 것"
    >
      {messages === null ? (
        // 메시지를 정하는 화면(#107)이 들어오기 전이라 "어디서 적으라"는 안내는 아직 안 씀
        <p className={styles.empty}>이 회차는 꼭 전달할 메시지 없이 분석했어요.</p>
      ) : (
        <>
          {messages.missed.length === 0 ? (
            <p className={`${styles.box} ${styles.boxGood}`}>
              메시지 {messages.total}개를 모두 말했어요.
            </p>
          ) : (
            <ul className={styles.list}>
              {messages.missed.map((message, index) => (
                <li
                  key={`${index}-${message.id ?? ''}`}
                  className={`${styles.box} ${styles.boxDanger}`}
                >
                  <strong className={styles.quote}>“{message.text}”</strong>
                  {message.reason !== null && (
                    <span className={styles.boxText}>{message.reason}</span>
                  )}
                </li>
              ))}
            </ul>
          )}
          {messages.delivered.length > 0 && (
            <>
              <button
                type="button"
                className={styles.more}
                aria-expanded={isDeliveredOpen}
                onClick={() => setIsDeliveredOpen((open) => !open)}
              >
                전달한 메시지 {messages.delivered.length}개{' '}
                <span className={styles.moreToggle}>{isDeliveredOpen ? '접기 ⌃' : '보기 ⌄'}</span>
              </button>
              {/* 접혀 있어도 그려 두고 hidden으로만 숨김 → 인쇄할 때는 CSS로 펼쳐서 같이 찍힘 */}
              <ul className={`${styles.list} ${styles.deliveredList}`} hidden={!isDeliveredOpen}>
                {messages.delivered.map((message, index) => (
                  <li key={`${index}-${message.id ?? ''}`} className={styles.delivered}>
                    <span className={styles.deliveredText}>{message.text}</span>
                    {message.quote !== null && (
                      <span className={styles.boxText}>“{message.quote}”</span>
                    )}
                    {message.startSec !== null && (
                      <SeekButton
                        sec={message.startSec}
                        label="장면 보기"
                        canSeek={canSeek}
                        onSeek={onSeek}
                      />
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </Card>
  );
}

// ── 숫자 대조 ──

function NumbersCard({
  numbers,
  canSeek,
  onSeek,
}: {
  numbers: ReportNumbers | null;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  return (
    <Card
      accent={styles.accentWarn}
      title="숫자 대조"
      sub="발표에서 말한 숫자를 올린 문서와 맞춰 봤어요"
    >
      {numbers === null ? (
        // 엔진은 제안서가 없으면 발표 자료·스크립트로 대조함 → null = 맞춰 볼 문서가 하나도 없었음
        <p className={styles.empty}>맞춰 볼 숫자가 있는 문서가 없어서 대조하지 않았어요.</p>
      ) : numbers.mismatches.length === 0 ? (
        <p className={`${styles.box} ${styles.boxGood}`}>
          {numbers.matched > 0
            ? `말한 숫자 ${numbers.matched}개가 문서와 맞았어요.`
            : '문서와 맞춰 볼 숫자를 말하지 않았어요.'}
        </p>
      ) : (
        <ul className={styles.list}>
          {numbers.mismatches.map((mismatch, index) => {
            const chip = mismatch.kind === null ? null : numberKindChip(mismatch.kind);
            return (
              <li key={index} className={`${styles.box} ${styles.boxPlain}`}>
                <span className={styles.boxHead}>
                  <strong className={styles.quoteSm}>“{mismatch.sentence ?? mismatch.said}”</strong>
                  {chip !== null && (
                    <span className={`${shared.chip} ${shared[chip.tone]}`}>{chip.text}</span>
                  )}
                </span>
                {/* 엉뚱한 문장과 짝지었을 수 있어서 문서 쪽 문장도 같이 보여 줌 (사용자가 직접 판단) */}
                {mismatch.docSentence !== null && (
                  <span className={styles.docSentence}>“{mismatch.docSentence}”</span>
                )}
                {mismatch.screenEvidence && (
                  <span className={styles.docSentence}>
                    영상 속 {mismatch.screenEvidence.slide}장 · “{mismatch.screenEvidence.quote}”
                  </span>
                )}
                <span className={styles.boxFoot}>
                  <span className={styles.boxText}>
                    문서: {mismatch.source ?? '–'} · {mismatch.docFragment ?? '–'}
                  </span>
                  {mismatch.startSec !== null && (
                    <SeekButton
                      sec={mismatch.startSec}
                      label="보기"
                      canSeek={canSeek}
                      onSeek={onSeek}
                    />
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

// ── 내 말버릇 ──

function HabitsCard({ habits }: { habits: ReportHabits | null }) {
  const rows = habits === null ? [] : pickHabitRows(habits);
  const shares = habits?.endings ? endingShares(habits.endings) : null;

  return (
    <Card
      accent={styles.accentPrimary}
      title="내 말버릇"
      sub="대본에 없는데 반복된 말 · 점수에는 안 들어가요"
    >
      {habits === null ? (
        <p className={styles.empty}>이 회차는 말버릇을 분석하기 전에 만든 리포트예요.</p>
      ) : (
        <>
          {rows.length === 0 ? (
            <p className={styles.empty}>눈에 띄게 반복된 말이 없어요.</p>
          ) : (
            <ul className={styles.list}>
              {rows.map((row) => (
                <li key={row.key} className={styles.habit}>
                  <strong className={styles.quoteSm}>“{row.text}”</strong>
                  <span className={styles.boxText}>{row.hint}</span>
                  <span className={styles.habitValue}>{row.value}</span>
                </li>
              ))}
            </ul>
          )}
          {shares !== null && habits.endings !== null && (
            <div className={styles.endings}>
              <span className={styles.boxText}>말끝</span>
              <div className={styles.endingBar} aria-hidden="true">
                <span className={styles.endingNida} style={{ flexGrow: shares.nida }} />
                <span className={styles.endingYo} style={{ flexGrow: shares.yo }} />
                <span className={styles.endingOther} style={{ flexGrow: shares.other }} />
              </div>
              <span className={styles.boxText}>
                ~니다 {shares.nida}% · ~요 {shares.yo}% · 그 밖 {shares.other}%
                {habits.endings.hedgeFlag && ` · ‘~것 같습니다’ ${habits.endings.hedgeCount}번`}
              </span>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
