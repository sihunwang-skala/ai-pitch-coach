// components/CoachChat/CoachChat.tsx — AI 코치 대화창 (화면 오른쪽 아래 버튼 → 창)
// 피그마는 거의 모든 화면 오른쪽 아래에 'AI 코치' 버튼이 있음 → 헤더 틀(layouts/CoachLauncher)이 한 번만 띄움
// 답의 근거: 회차 리포트 + 올린 자료(RFP · 제안서 · 발표 자료 · 스크립트 · 핵심 메시지) (백엔드 #192 · 엔진 #189)
// 회차는 리포트 화면이면 보고 있는 회차, 그 밖에서는 마지막으로 분석이 끝난 회차. 리허설 전이면 자료만으로 답함
// 제안 밖(내 제안)이면 창은 열리지만 이유 한 줄과 함께 입력칸을 꺼 둠
// 질문 하나에 답 하나. 대화는 이 탭에서만 기억하고 서버에 저장하지 않음
// 창을 처음 열면 코치가 먼저 한 줄을 걺(빠뜨린 메시지, 없으면 intro). 그 아래 칩으로 넣을 문장을 물을 수 있음
// 예시 질문 칩은 묻기 전에만. 질문을 하나 하면 거둠
// 답에 추천 문장이 있으면 [스크립트에 넣기] 칩으로 그 장 스크립트에 바로 넣음
// 근거 인용을 누르면 영상이 그 시각부터 재생 (리포트 화면에서만, onSeek)
// 버튼을 누르면 창이 버튼 자리(오른쪽 아래)에서 커지며 열리고 버튼은 사라짐. 닫으면 줄어들며 닫힌 뒤 버튼이 다시 나타남
// 창은 [닫기] · Esc 말고도 창 밖을 누르거나 다른 화면으로 가면 닫힘. 대화(turns)는 남아서 다시 열면 이어짐
// 모양은 피그마 'AI 코치 대화창 (열린 모습)'(aside.ai-coach)
// 답을 기다리는 동안 점 세 개가 통통 튀고, 답이 오면 글이 한 글자씩 써짐 (12/4 QA 7번). 움직임을 줄인 환경에서는 바로 보임
// 외부 AI 전송 안내는 대화 위(머리 바로 아래)에 둠 (12/4 QA 10번)
// docked: 발표 스크립트 화면 오른쪽 칸에 늘 열려 있는 카드 (피그마 aside.card.coach). 버튼·닫기 없이 같은 대화 기능
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import { useLocation } from 'react-router';
import { MAX_COACH_QUESTION } from '@/api/coach';
import { Toast } from '@/components/Toast/Toast';
import { useToast } from '@/hooks/useToast';
import { coachDataNotice } from '@/lib/aiDataNotice';
import { COACH_SUGGESTIONS } from '@/pages/Report/reportRules';
import {
  useAskCoachMutation,
  useCoachOpenerQuery,
  useInsertSuggestionMutation,
} from '@/queries/coach';
import type { CoachAnswer, CoachRef, CoachSuggestion } from '@/types/api';
import sendIcon from '@/assets/coach-send.svg';
import sparkIcon from '@/assets/coach-spark.svg';
import { formatClock } from '@/utils/duration';
import { openerQuestion, refSourceLabel, shouldCloseOnPointerDown } from './coachRules';
import styles from './CoachChat.module.css';
import { useTypewriter } from './useTypewriter';

const CLOSE_FALLBACK_MS = 400; // 닫는 움직임이 끝났다는 신호(animationend)가 안 오면 이 시간 뒤에 닫음 (닫는 움직임보다 김)

interface CoachChatProps {
  proposalId: number | null; // 제안 밖 화면(내 제안)이면 null
  attemptId: number | null; // 답의 근거로 삼을 회차. 없으면(리허설 전) null → 올린 자료만으로 답함
  intro: string; // 코치가 먼저 걸 말이 없을 때 보여 줄 한 줄 (잠겼으면 잠긴 이유)
  placeholder: string; // 입력칸 안내
  canSeek?: boolean; // 영상이 있고 보여 주는 중이면 true → 인용의 시각을 눌러 옮길 수 있음 (리포트 화면)
  onSeek?: (sec: number) => void;
  docked?: boolean; // true면 화면 안에 늘 열려 있는 카드 (발표 스크립트 화면)
  // [스크립트에 넣기] 직전에 부름 — 스크립트 화면이 쓰던 글을 먼저 저장하게. 실패하면(던지면) 넣지 않고 그 문구를 띄움
  onBeforeInsert?: () => Promise<void>;
  onInserted?: (slideNo: number) => void; // 넣은 뒤 (스크립트 화면이 그 장을 보여 주게)
}

// 주고받은 한 번: 질문 + (답 또는 실패 문구). 답을 기다리는 중이면 둘 다 null
interface Turn {
  id: number;
  question: string;
  answer: CoachAnswer | null;
  error: string | null;
  inserted: boolean; // 추천 문장을 스크립트에 넣었으면 true → [스크립트에 넣기] 칩을 다시 띄우지 않음
  typing: boolean; // 방금 온 답이라 글을 한 글자씩 써 보이는 중. 다 쓰면 false (창을 다시 열어도 다시 쓰지 않게)
}

// closed: 버튼만 / open: 창 (여는 움직임) / closing: 창이 닫히는 움직임 중 (끝나면 closed → 버튼)
type Phase = 'closed' | 'open' | 'closing';

export function CoachChat({
  proposalId,
  attemptId,
  intro,
  placeholder,
  canSeek = false,
  onSeek = () => undefined,
  docked = false,
  onBeforeInsert,
  onInserted,
}: CoachChatProps) {
  const [phase, setPhase] = useState<Phase>(docked ? 'open' : 'closed');
  const [draft, setDraft] = useState('');
  const [turns, setTurns] = useState<Turn[]>([]);
  const isLocked = proposalId === null;
  const dataNoticeId = useId();
  const ask = useAskCoachMutation(proposalId ?? 0, attemptId); // 잠겼으면 부르지 않음
  const insert = useInsertSuggestionMutation(proposalId ?? 0);
  const { toast, showToast } = useToast();
  const titleId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const fabRef = useRef<HTMLButtonElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  const toastRef = useRef<HTMLDivElement>(null);
  const nextIdRef = useRef(1);
  const [isPreparingInsert, setIsPreparingInsert] = useState(false); // 넣기 전 준비(onBeforeInsert)를 기다리는 중
  // 한 번이라도 열었는지 — 처음 화면을 열 때는 버튼에 포커스를 주지 않고, 버튼이 다시 나타나는 움직임도 열었다 닫은 뒤에만
  const [hasOpened, setHasOpened] = useState(docked); // 늘 열린 카드는 처음부터 연 것으로 → 첫 말을 바로 받음
  // 코치가 먼저 거는 한 줄 — 처음 열 때 받음. 못 받거나 할 말이 없으면 intro
  const opener = useCoachOpenerQuery(proposalId, attemptId, hasOpened);
  const openerLine = opener.data ?? null;

  // 다 닫힌 뒤 포커스를 버튼으로 돌려줄지 — [닫기] · Esc는 돌려주고, 창 밖을 누르거나 화면을 옮겨 닫으면
  // 사용자가 누른 곳의 포커스를 뺏지 않게 돌려주지 않음
  const [focusFabOnClose, setFocusFabOnClose] = useState(true);
  const { pathname } = useLocation();
  const [lastPathname, setLastPathname] = useState(pathname);

  const isOpen = phase !== 'closed';

  function close(returnFocus = true) {
    if (phase !== 'open') return;
    setFocusFabOnClose(returnFocus);
    setPhase('closing');
  }

  // 다른 화면으로 가면 닫음 (늘 열린 카드는 그대로). 그리는 중에 바로 맞춤 — 옮긴 화면에서 창이 한 번 더 보이지 않게
  if (pathname !== lastPathname) {
    setLastPathname(pathname);
    if (!docked) close(false);
  }

  // 창 밖을 누르면 닫음 (늘 열린 카드는 그대로). 창이 띄운 안내(토스트)를 누른 것은 창 안으로 봄
  // 열기 버튼은 창이 열려 있는 동안 그리지 않아서, 버튼을 눌러 닫혔다 바로 다시 열리는 일은 없음
  // capture로 받음 — 화면 쪽에서 눌림 전파를 막아도 닫히게
  useEffect(() => {
    if (docked || phase !== 'open') return;
    function handlePointerDown(event: PointerEvent) {
      const target = event.target instanceof Node ? event.target : null;
      if (shouldCloseOnPointerDown(target, panelRef.current, [toastRef.current])) {
        setFocusFabOnClose(false);
        setPhase('closing');
      }
    }
    document.addEventListener('pointerdown', handlePointerDown, true);
    return () => document.removeEventListener('pointerdown', handlePointerDown, true);
  }, [docked, phase]);

  // 닫는 움직임이 끝나면 버튼으로. animationend가 안 오는 경우(움직임이 꺼진 환경 등)를 대비해 시간으로도 닫음
  useEffect(() => {
    if (phase !== 'closing') return;
    const timer = setTimeout(() => setPhase('closed'), CLOSE_FALLBACK_MS);
    return () => clearTimeout(timer);
  }, [phase]);

  // 열면 바로 질문을 쓸 수 있게, 닫으면 포커스를 버튼으로 돌려줌 → 키보드로 다시 열기 쉽게 (#134 리뷰 4)
  useEffect(() => {
    if (docked) return; // 늘 열린 카드는 화면을 열 때 포커스를 가져가지 않음
    if (phase === 'open') {
      inputRef.current?.focus();
    } else if (phase === 'closed' && hasOpened && focusFabOnClose) {
      fabRef.current?.focus();
    }
  }, [docked, phase, hasOpened, focusFabOnClose]);

  // 새 질문·답이 붙으면 맨 아래로. 답을 한 글자씩 쓰는 동안에도 따라 내려감 (onGrow)
  const scrollToEnd = useCallback(() => {
    const log = logRef.current;
    if (log !== null) log.scrollTop = log.scrollHeight;
  }, []);
  useEffect(() => scrollToEnd(), [turns, scrollToEnd]);

  function send(text: string) {
    const question = text.trim();
    if (question === '' || ask.isPending || isLocked) return;
    const id = nextIdRef.current++;
    setTurns((prev) => [
      ...prev,
      { id, question, answer: null, error: null, inserted: false, typing: false },
    ]);
    setDraft('');
    ask.mutate(question, {
      onSuccess: (answer) =>
        setTurns((prev) =>
          prev.map((turn) => (turn.id === id ? { ...turn, answer, typing: true } : turn)),
        ),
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

  // 추천 문장을 그 장 스크립트에 넣음. 넣은 뒤에는 그 답의 칩을 거둠
  async function insertSuggestion(turnId: number, suggestion: CoachSuggestion) {
    if (insert.isPending || isPreparingInsert) return;
    if (onBeforeInsert !== undefined) {
      setIsPreparingInsert(true);
      try {
        await onBeforeInsert();
      } catch (error) {
        showToast(error instanceof Error ? error.message : '스크립트에 넣지 못했어요');
        return;
      } finally {
        setIsPreparingInsert(false);
      }
    }
    insert.mutate(suggestion, {
      onSuccess: () => {
        setTurns((prev) =>
          prev.map((turn) => (turn.id === turnId ? { ...turn, inserted: true } : turn)),
        );
        showToast(`${suggestion.slideNo}장 스크립트에 넣었어요`);
        onInserted?.(suggestion.slideNo);
      },
      onError: (error) => showToast(error.message),
    });
  }

  // 칩: 아직 묻기 전에는 예시 질문, 답을 받은 뒤에는 (있으면) [스크립트에 넣기]만. 답을 기다리는 동안은 숨김
  // - 마지막 답에 추천 문장이 있으면 [스크립트에 넣기]
  // - 코치가 먼저 말을 걸었으면 맨 앞에 그 메시지를 넣을 문장 묻기
  // - 예시 질문은 리포트를 근거로 한 것이라 회차가 있을 때만
  const lastTurn = turns.at(-1);
  const lastSuggestion = lastTurn?.answer?.suggestion ?? null;
  const insertTarget =
    lastTurn !== undefined && lastSuggestion !== null && !lastTurn.inserted
      ? { turnId: lastTurn.id, suggestion: lastSuggestion }
      : null;
  const questions = [
    ...(openerLine !== null ? [openerQuestion(openerLine.messageText)] : []),
    ...(attemptId !== null ? COACH_SUGGESTIONS : []),
  ];
  // 질문을 하나 하면(칩이든 직접 쓴 글이든) 예시 질문은 거둠 — 대화가 보일 자리를 남기려고 (팀 목록 'AI 코치: 질문 하나 하면 아래 추천 문구 숨기기')
  const hideExamples = isLocked || turns.length > 0;
  const suggestions = hideExamples ? [] : questions;
  // 답을 써 보이는 동안에도 칩은 숨김 — 다 쓴 뒤에 [스크립트에 넣기]가 나타남
  const isTyping = lastTurn?.typing ?? false;
  const showChips =
    !ask.isPending && !isTyping && (insertTarget !== null || suggestions.length > 0);

  const chips = showChips && (
    <ul className={styles.suggestions} aria-label="예시 질문">
      {insertTarget !== null && (
        <li>
          <button
            type="button"
            className={styles.suggestion}
            disabled={insert.isPending || isPreparingInsert}
            onClick={() => void insertSuggestion(insertTarget.turnId, insertTarget.suggestion)}
          >
            스크립트에 넣기
          </button>
        </li>
      )}
      {suggestions.map((suggestion) => (
        <li key={suggestion}>
          <button type="button" className={styles.suggestion} onClick={() => send(suggestion)}>
            {suggestion}
          </button>
        </li>
      ))}
    </ul>
  );

  const log = (
    <div className={styles.log} ref={logRef} aria-live="polite">
      {openerLine !== null ? (
        <CoachLine docked={docked}>
          <div className={styles.answer}>
            <p className={styles.answerText}>{openerLine.text}</p>
          </div>
        </CoachLine>
      ) : (
        // 첫 말을 받는 동안에는 비워 둠 (안내가 잠깐 떴다 바뀌지 않게)
        turns.length === 0 && !opener.isLoading && <p className={styles.empty}>{intro}</p>
      )}
      {turns.map((turn) => (
        <div key={turn.id} className={styles.turn}>
          <p className={styles.question}>{turn.question}</p>
          <CoachLine docked={docked}>
            {turn.answer !== null && (
              <AnswerBubble
                answer={turn.answer}
                typing={turn.typing}
                canSeek={canSeek}
                onSeek={onSeek}
                onTyped={() =>
                  setTurns((prev) =>
                    prev.map((item) => (item.id === turn.id ? { ...item, typing: false } : item)),
                  )
                }
                onGrow={scrollToEnd}
              />
            )}
            {turn.error !== null && (
              <p className={`${styles.answer} ${styles.failed}`} role="alert">
                {turn.error}
              </p>
            )}
            {turn.answer === null && turn.error === null && (
              <p className={`${styles.answer} ${styles.waiting}`} role="status">
                <span className={styles.dots} aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </span>
                <span className={styles.srOnly}>답을 쓰는 중</span>
              </p>
            )}
          </CoachLine>
        </div>
      ))}
      {/* 창: 칩이 대화 안(마지막 답 아래). 늘 열린 카드: 대화와 입력칸 사이 (피그마 ul.quick) */}
      {!docked && chips}
    </div>
  );

  // 500자는 서버·엔진 한도
  const notice = (
    <p id={dataNoticeId} className={styles.dataNotice}>
      {coachDataNotice(attemptId !== null)}
    </p>
  );
  const form = (
    <form onSubmit={handleSubmit}>
      <div className={styles.inputBox}>
        <input
          ref={inputRef}
          type="text"
          className={styles.input}
          value={draft}
          maxLength={MAX_COACH_QUESTION}
          placeholder={placeholder}
          aria-label="AI 코치에게 물을 질문"
          aria-describedby={dataNoticeId}
          disabled={isLocked}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button
          type="submit"
          className={styles.send}
          disabled={isLocked || ask.isPending || draft.trim() === ''}
          aria-label={docked ? '보내기' : undefined}
        >
          {/* 창: "보내기" 글자 / 늘 열린 카드: 동그란 화살표 버튼 (피그마 button.send) */}
          {docked ? <img src={sendIcon} alt="" width={16} height={16} /> : '보내기'}
        </button>
      </div>
    </form>
  );

  // 늘 열린 카드 (발표 스크립트 화면): 버튼·닫기·여닫는 움직임 없음
  if (docked) {
    return (
      <>
        <aside className={styles.docked} aria-labelledby={titleId}>
          <header className={styles.head}>
            <h2 id={titleId} className={styles.title}>
              AI 코치
            </h2>
          </header>
          {notice}
          {log}
          {chips}
          {form}
        </aside>
        {toast !== null && <Toast message={toast} />}
      </>
    );
  }

  // 창이 열려 있거나 닫히는 중이면 버튼은 없음 → 다 닫힌 뒤에 다시 나타남 (한 번 열었다 닫은 뒤에만 나타나는 움직임)
  if (!isOpen) {
    return (
      <button
        type="button"
        ref={fabRef}
        className={`${styles.fab} ${hasOpened ? styles.fabReturn : ''}`}
        onClick={() => {
          setHasOpened(true);
          setPhase('open');
        }}
      >
        ✦ AI 코치
      </button>
    );
  }

  return (
    <>
      <section
        ref={panelRef}
        className={`${styles.panel} ${phase === 'closing' ? styles.closing : ''}`}
        role="dialog"
        aria-labelledby={titleId}
        onKeyDown={(event) => {
          if (event.key === 'Escape') close();
        }}
        onAnimationEnd={(event) => {
          // 창 자체의 닫는 움직임만 (안쪽 요소의 움직임 신호는 건너뜀)
          if (event.target === event.currentTarget && phase === 'closing') setPhase('closed');
        }}
      >
        <header className={styles.head}>
          <h2 id={titleId} className={styles.title}>
            AI 코치
          </h2>
          <button type="button" className={styles.close} onClick={() => close()}>
            닫기
          </button>
        </header>
        {notice}
        {log}
        {/* 피그마: 둥근 한 줄 칸 안에 "보내기" */}
        {form}
      </section>
      {/* 창 밖에 그림 — 창은 여닫는 움직임(transform) 때문에 안에 두면 화면 아래가 아니라 창 기준으로 뜸
          감싼 칸은 상자를 만들지 않음(display: contents). 창 밖 누르기에서 이 안내는 창 안으로 보려고 둠 */}
      <div ref={toastRef} className={styles.toastSlot}>
        {toast !== null && <Toast message={toast} />}
      </div>
    </>
  );
}

// 코치의 말 한 줄. 늘 열린 카드에서는 앞에 동그란 ✦ 표시를 붙임 (피그마 li.coach), 창에서는 그대로
function CoachLine({ docked, children }: { docked: boolean; children: ReactNode }) {
  if (!docked) return <>{children}</>;
  return (
    <div className={styles.coachLine}>
      <span className={styles.avatar} aria-hidden="true">
        <img src={sparkIcon} alt="" width={14} height={14} />
      </span>
      {children}
    </div>
  );
}

// 답 하나: 답 글 + 근거 인용 + (있으면) 확인이 필요한 숫자·말
// typing이면 답 글을 한 글자씩 써 보이고, 다 쓴 뒤에 추천 문장·근거가 나타남 (onTyped)
function AnswerBubble({
  answer,
  typing,
  canSeek,
  onSeek,
  onTyped,
  onGrow,
}: {
  answer: CoachAnswer;
  typing: boolean;
  canSeek: boolean;
  onSeek: (sec: number) => void;
  onTyped: () => void;
  onGrow: () => void;
}) {
  const shown = useTypewriter(answer.answer, typing, onTyped);
  useEffect(() => onGrow(), [shown, onGrow]);
  const isTyping = typing && shown < answer.answer.length;
  return (
    <div className={`${styles.answer} ${answer.answerable ? '' : styles.unanswerable}`}>
      {isTyping ? (
        <p className={styles.answerText}>
          {/* 화면 읽기 프로그램에는 다 쓴 글을 한 번에 (한 글자씩 읽히지 않게) */}
          <span aria-hidden="true">
            {answer.answer.slice(0, shown)}
            <span className={styles.caret} />
          </span>
          <span className={styles.srOnly}>{answer.answer}</span>
        </p>
      ) : (
        <p className={styles.answerText}>{answer.answer}</p>
      )}
      {!isTyping && <AnswerExtras answer={answer} canSeek={canSeek} onSeek={onSeek} />}
    </div>
  );
}

// 답 글 아래: 추천 문장 · 근거 인용 · 확인이 필요한 숫자·말 — 답 글을 다 쓴 뒤 살짝 떠오르며 나타남
function AnswerExtras({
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
    <div className={styles.extras}>
      {/* 피그마: “넣을 문장” 약 8초 분량이에요. */}
      {answer.suggestion !== null && (
        <p className={styles.answerText}>
          “{answer.suggestion.text}” 약 {answer.suggestion.seconds}초 분량이에요.
        </p>
      )}
      {answer.refs.length > 0 && (
        <ul className={styles.refs}>
          {answer.refs.map((ref, index) => (
            <RefLine key={index} coachRef={ref} canSeek={canSeek} onSeek={onSeek} />
          ))}
        </ul>
      )}
      {/* AI가 근거에 없는 숫자나 말을 썼을 수 있음 → 그대로 믿지 않게 따로 표시 (엔진이 골라 줌) */}
      {unverified.length > 0 && (
        <p className={styles.unverified}>확인이 필요해요: 근거에 없는 {unverified.join(', ')}</p>
      )}
    </div>
  );
}

// 근거 인용 한 줄
// - 발표 전사문: "▶ 06:58 · 7장 · '…'" (시각을 누르면 그 장면부터 재생)
// - 자료: "RFP 12쪽 · '…'"처럼 어디서 나왔는지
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
  const sourceLabel = refSourceLabel(coachRef);
  return (
    <li className={styles.ref}>
      {sourceLabel !== null && <span className={styles.slide}>{sourceLabel}</span>}
      {time !== null &&
        (canSeek ? (
          <button type="button" className={styles.seek} onClick={() => onSeek(startSec ?? 0)}>
            ▶ {time}
          </button>
        ) : (
          <span className={styles.time}>{time}</span>
        ))}
      {sourceLabel === null && slide !== null && <span className={styles.slide}>{slide}장</span>}
      <span className={styles.quote}>
        “{quote}”
        {slideInAnswer === false && <span className={styles.otherSlide}> (다른 장에서 한 말)</span>}
      </span>
    </li>
  );
}
