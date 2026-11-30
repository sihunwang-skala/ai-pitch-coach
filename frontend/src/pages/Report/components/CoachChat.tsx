// pages/Report/components/CoachChat.tsx — AI 코치 대화창 (리포트 오른쪽 아래 버튼 → 창)
// 이 회차 리포트를 근거로 질문 하나에 답 하나 (엔진 #125). 대화는 이 화면에서만 기억하고 서버에 저장하지 않음
// 근거 인용을 누르면 영상이 그 시각부터 재생 (리포트의 다른 "장면 보기"와 같은 onSeek)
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
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const nextIdRef = useRef(1);

  // 열면 바로 질문을 쓸 수 있게
  useEffect(() => {
    if (isOpen) inputRef.current?.focus();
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

  // Enter = 보내기, Shift+Enter = 줄 바꿈. 한글 조합 중(isComposing)에는 보내지 않음 (마지막 글자가 두 번 들어감)
  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send(draft);
    }
  }

  if (!isOpen) {
    return (
      <button type="button" className={styles.fab} onClick={() => setIsOpen(true)}>
        ✦ AI 코치에게 묻기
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
        <div>
          <h2 id={titleId} className={styles.title}>
            AI 코치
          </h2>
          <p className={styles.sub}>이 리포트를 근거로 답해요. 대화는 저장되지 않아요.</p>
        </div>
        <button
          type="button"
          className={styles.close}
          aria-label="AI 코치 닫기"
          onClick={() => setIsOpen(false)}
        >
          ✕
        </button>
      </header>

      <div className={styles.log} ref={logRef} aria-live="polite">
        {turns.length === 0 && (
          <div className={styles.empty}>
            <p>발표에 대해 궁금한 걸 물어보세요.</p>
            <ul className={styles.suggestions}>
              {COACH_SUGGESTIONS.map((suggestion) => (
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
          </div>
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
      </div>

      <form className={styles.form} onSubmit={handleSubmit}>
        <textarea
          ref={inputRef}
          className={styles.input}
          value={draft}
          rows={2}
          maxLength={MAX_COACH_QUESTION}
          placeholder="예: 어디를 먼저 고치면 좋을까요?"
          aria-label="AI 코치에게 물을 질문"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        <div className={styles.formFoot}>
          <span className={styles.count}>
            {draft.length}/{MAX_COACH_QUESTION}
          </span>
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
