// pages/Report/components/CoachChat.tsx — AI 코치 대화창 (리포트 오른쪽 아래 버튼 → 창)
// 이 회차 리포트를 근거로 질문 하나에 답 하나 (엔진 #125). 대화는 이 화면에서만 기억하고 서버에 저장하지 않음
// 근거 인용을 누르면 영상이 그 시각부터 재생 (리포트의 다른 "장면 보기"와 같은 onSeek)
// 모양은 피그마 'AI 코치 대화창 (열린 모습)'(aside.ai-coach). 피그마는 모든 화면에 버튼이 있지만 답의 근거가 회차 리포트라 리포트에만 둠
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { MAX_COACH_QUESTION } from '@/api/coach';
import { useAskCoachMutation } from '@/queries/coach';
import type { CoachAnswer, CoachRef } from '@/types/api';
import { formatClock } from '@/utils/duration';
import { COACH_SUGGESTIONS } from '../reportRules';
import styles from './CoachChat.module.css';

interface CoachChatProps {
  proposalId: number;
  attemptId: number;
  canSeek: boolean; // 영상이 있고 보여 주는 중이면 true → 인용의 시각을 눌러 옮길 수 있음
  onSeek: (sec: number) => void;
}

// 주고받은 한 번: 질문 + (답 또는 실패 문구). 답을 기다리는 중이면 둘 다 null
interface Turn {
  id: number;
  question: string;
  answer: CoachAnswer | null;
  error: string | null;
}

export function CoachChat({ proposalId, attemptId, canSeek, onSeek }: CoachChatProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [draft, setDraft] = useState('');
  const [turns, setTurns] = useState<Turn[]>([]);
  const ask = useAskCoachMutation(proposalId, attemptId);
  const titleId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const fabRef = useRef<HTMLButtonElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const nextIdRef = useRef(1);
  const wasOpenedRef = useRef(false); // 한 번이라도 열었는지 (처음 화면을 열 때 버튼에 포커스를 주지 않게)

  // 열면 바로 질문을 쓸 수 있게, 닫으면 포커스를 버튼으로 돌려줌 → 키보드로 다시 열기 쉽게 (#134 리뷰 4)
  useEffect(() => {
    if (isOpen) {
      wasOpenedRef.current = true;
      inputRef.current?.focus();
    } else if (wasOpenedRef.current) {
      fabRef.current?.focus();
    }
  }, [isOpen]);

  // 새 질문·답이 붙으면 맨 아래로
  useEffect(() => {
    const log = logRef.current;
    if (log !== null) log.scrollTop = log.scrollHeight;
  }, [turns]);

  function send(text: string) {
    const question = text.trim();
    if (question === '' || ask.isPending) return;
    const id = nextIdRef.current++;
    setTurns((prev) => [...prev, { id, question, answer: null, error: null }]);
    setDraft('');
    ask.mutate(question, {
      onSuccess: (answer) =>
        setTurns((prev) => prev.map((turn) => (turn.id === id ? { ...turn, answer } : turn))),
      // 서버 문구를 그대로 (예: "AI 코치가 지금 답하지 못했어요. 잠시 뒤 다시 물어봐 주세요")
      onError: (error) =>
        setTurns((prev) =>
          prev.map((turn) => (turn.id === id ? { ...turn, error: error.message } : turn)),
        ),
    });
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    send(draft);
  }

  // Enter = 보내기. 한글 조합 중(isComposing)에는 보내지 않음 (마지막 글자가 두 번 들어감)
  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send(draft);
    }
  }

  // 예시 질문 칩: 비어 있을 때와 마지막 답 아래에 (피그마). 이미 물은 질문은 빼고, 답을 기다리는 동안은 숨김
  const asked = new Set(turns.map((turn) => turn.question));
  const suggestions = ask.isPending ? [] : COACH_SUGGESTIONS.filter((q) => !asked.has(q));

  if (!isOpen) {
    return (
      <button type="button" ref={fabRef} className={styles.fab} onClick={() => setIsOpen(true)}>
        ✦ AI 코치
      </button>
    );
  }

  return (
    <section
      className={styles.panel}
      role="dialog"
      aria-labelledby={titleId}
      onKeyDown={(event) => {
        if (event.key === 'Escape') setIsOpen(false);
      }}
    >
      <header className={styles.head}>
        <h2 id={titleId} className={styles.title}>
          AI 코치
        </h2>
        <button type="button" className={styles.close} onClick={() => setIsOpen(false)}>
          닫기
        </button>
      </header>

      <div className={styles.log} ref={logRef} aria-live="polite">
        {turns.length === 0 && (
          <p className={styles.empty}>이 리포트를 근거로 답해요. 대화는 저장되지 않아요.</p>
        )}
        {turns.map((turn) => (
          <div key={turn.id} className={styles.turn}>
            <p className={styles.question}>{turn.question}</p>
            {turn.answer !== null && (
              <AnswerBubble answer={turn.answer} canSeek={canSeek} onSeek={onSeek} />
            )}
            {turn.error !== null && (
              <p className={`${styles.answer} ${styles.failed}`} role="alert">
                {turn.error}
              </p>
            )}
            {turn.answer === null && turn.error === null && (
              <p className={`${styles.answer} ${styles.waiting}`}>답을 쓰는 중…</p>
            )}
          </div>
        ))}
        {suggestions.length > 0 && (
          <ul className={styles.suggestions} aria-label="예시 질문">
            {suggestions.map((suggestion) => (
              <li key={suggestion}>
                <button
                  type="button"
                  className={styles.suggestion}
                  onClick={() => send(suggestion)}
                >
                  {suggestion}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* 피그마: 둥근 한 줄 칸 안에 "보내기". 500자는 서버·엔진 한도 */}
      <form className={styles.form} onSubmit={handleSubmit}>
        <div className={styles.inputBox}>
          <input
            ref={inputRef}
            type="text"
            className={styles.input}
            value={draft}
            maxLength={MAX_COACH_QUESTION}
            placeholder="이 리포트에 대해 물어보기"
            aria-label="AI 코치에게 물을 질문"
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={handleKeyDown}
          />
          <button
            type="submit"
            className={styles.send}
            disabled={ask.isPending || draft.trim() === ''}
          >
            보내기
          </button>
        </div>
      </form>
    </section>
  );
}

// 답 하나: 답 글 + 근거 인용 + (있으면) 확인이 필요한 숫자·말
function AnswerBubble({
  answer,
  canSeek,
  onSeek,
}: {
  answer: CoachAnswer;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  const unverified = [
    ...answer.unverifiedNumbers,
    ...answer.unverifiedQuotes.map((quote) => `“${quote}”`),
  ];
  return (
    <div className={`${styles.answer} ${answer.answerable ? '' : styles.unanswerable}`}>
      <p className={styles.answerText}>{answer.answer}</p>
      {answer.refs.length > 0 && (
        <ul className={styles.refs}>
          {answer.refs.map((ref, index) => (
            <RefLine key={index} coachRef={ref} canSeek={canSeek} onSeek={onSeek} />
          ))}
        </ul>
      )}
      {/* AI가 리포트·전사문에 없는 숫자나 말을 썼을 수 있음 → 그대로 믿지 않게 따로 표시 (엔진이 골라 줌) */}
      {unverified.length > 0 && (
        <p className={styles.unverified}>
          확인이 필요해요: 리포트·발표에 없는 {unverified.join(', ')}
        </p>
      )}
    </div>
  );
}

// 근거 인용 한 줄: "▶ 06:58 · 7장 · '…'" (시각을 누르면 그 장면부터 재생)
function RefLine({
  coachRef,
  canSeek,
  onSeek,
}: {
  coachRef: CoachRef;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  const { quote, startSec, slide, slideInAnswer } = coachRef;
  const time = startSec === null ? null : formatClock(Math.round(startSec));
  return (
    <li className={styles.ref}>
      {time !== null &&
        (canSeek ? (
          <button type="button" className={styles.seek} onClick={() => onSeek(startSec ?? 0)}>
            ▶ {time}
          </button>
        ) : (
          <span className={styles.time}>{time}</span>
        ))}
      {slide !== null && <span className={styles.slide}>{slide}장</span>}
      <span className={styles.quote}>
        “{quote}”
        {slideInAnswer === false && <span className={styles.otherSlide}> (다른 장에서 한 말)</span>}
      </span>
    </li>
  );
}
