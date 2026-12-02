// pages/Report/components/QaThreads.tsx — 질문과 꼬리질문 (피그마 v5 section.card.qa-threads)
// 왼쪽: 위원이 처음 물은 질문 목록 (번호 · 질문 · 위원 · 꼬리질문 수와 판정 점 · 묶음 상태)
// 오른쪽: 고른 질문의 대화 — 질문(왼쪽 말풍선 + [+] 다음 회차에 넣기) · 답(오른쪽 말풍선 + 판정 · 태그 · 걸린 시간)
// 판정 칩을 누르면 잘한 점 · 아쉬운 점 · 이렇게 답해 보세요를 펼침 (맞음이 아니면 처음부터 펼쳐 둠)
import { useState } from 'react';
import type { QaAnswerItem, QaQuestionSet, QaReport, QaVerdict } from '@/types/api';
import {
  evaluatorName,
  firstQuestion,
  followupSummary,
  formatAnswerTime,
  hasFeedback,
  itemHeading,
  pickState,
  setDuration,
  setMarks,
  setStatusTone,
  VERDICT_ORDER,
  verdictTone,
  type QaPickState,
  type QaPicks,
} from '../qaReportRules';
import styles from './QaReport.module.css';

// + 버튼 설명 (마우스를 올리면 · 화면 읽기)
const PICK_LABEL: Record<QaPickState, string> = {
  none: '다음 회차에 넣을 질문으로 고르기',
  picked: '고른 질문에서 빼기',
  added: '다음 회차에 넣었어요',
};

interface QaThreadsProps {
  report: QaReport;
  titleId: string;
  picks: QaPicks; // 넣으려고 골라 둔 질문 (아직 서버에 안 넣음)
  isBusy: boolean; // 다음 회차에 넣는 중 — 그동안 [+]는 모두 꺼 둠
  onToggleNext: (question: string) => void;
}

export function QaThreads({ report, titleId, picks, isBusy, onToggleNext }: QaThreadsProps) {
  const [selected, setSelected] = useState(0);
  const current = report.sets[selected] ?? report.sets[0];

  return (
    <>
      <div className={styles.cardHead}>
        <h2 id={titleId} className={styles.cardTitle}>
          질문과 꼬리질문
        </h2>
        <span className={styles.legend}>
          답변마다
          {VERDICT_ORDER.map((verdict) => (
            <span key={verdict} className={`${styles.legendItem} ${styles[verdictTone(verdict)]}`}>
              <span className={styles.legendDot} aria-hidden="true" />
              {verdict}
            </span>
          ))}
        </span>
      </div>

      {report.sets.length === 0 ? (
        <p className={styles.cardNote}>이번 연습에서 답한 질문이 없어요.</p>
      ) : (
        <div className={styles.threads}>
          <ol className={styles.questionList} aria-label="질문 목록">
            {report.sets.map((set, index) => (
              <li key={set.n}>
                <QuestionRow
                  set={set}
                  evaluator={evaluatorName(report, set.evaluator)}
                  isCurrent={set === current}
                  onSelect={() => setSelected(index)}
                />
              </li>
            ))}
          </ol>
          {current !== undefined && (
            <Thread
              // 질문을 바꾸면 펼침 상태도 처음부터 (key)
              key={current.n}
              set={current}
              evaluator={evaluatorName(report, current.evaluator)}
              pickOf={(question) => pickState(report, picks, question)}
              isBusy={isBusy}
              onToggleNext={onToggleNext}
            />
          )}
        </div>
      )}
    </>
  );
}

function QuestionRow({
  set,
  evaluator,
  isCurrent,
  onSelect,
}: {
  set: QaQuestionSet;
  evaluator: string;
  isCurrent: boolean;
  onSelect: () => void;
}) {
  const first = firstQuestion(set);
  const followups = followupSummary(set);
  return (
    <button
      type="button"
      className={styles.questionButton}
      aria-current={isCurrent ? 'true' : undefined}
      onClick={onSelect}
    >
      <span className={styles.questionNo}>{set.n}</span>
      <span className={styles.questionText}>
        <span className={styles.questionTitle}>{first?.question ?? ''}</span>
        <span className={styles.questionMeta}>{[evaluator, ...setMarks(set)].join(' · ')}</span>
        {followups !== null && (
          <span className={styles.followups}>
            ㄴ {followups.text}
            {followups.items.map((item) => (
              <VerdictDot key={item.n} verdict={item.verdict} />
            ))}
          </span>
        )}
      </span>
      <span className={`${styles.chip} ${styles[setStatusTone(set.status)]}`}>
        <span className={styles.chipDot} aria-hidden="true" />
        {set.status}
      </span>
    </button>
  );
}

function VerdictDot({ verdict }: { verdict: QaVerdict | null }) {
  return (
    <span
      className={`${styles.dot} ${styles[verdictTone(verdict)]}`}
      title={verdict ?? '채점 안 됨'}
      aria-label={verdict ?? '채점 안 됨'}
      role="img"
    />
  );
}

function Thread({
  set,
  evaluator,
  pickOf,
  isBusy,
  onToggleNext,
}: {
  set: QaQuestionSet;
  evaluator: string;
  pickOf: (question: string) => QaPickState;
  isBusy: boolean;
  onToggleNext: (question: string) => void;
}) {
  const title = firstQuestion(set)?.question ?? '';
  const duration = formatAnswerTime(setDuration(set));
  // 펼친 답 (줄 번호). 처음에는 맞음이 아닌 답 중 피드백이 있는 것을 펼쳐 둠 (피그마: 부분 맞음 아래 '아쉬운 점')
  const [open, setOpen] = useState<Set<number>>(
    () =>
      new Set(
        set.items
          .filter((item) => item.verdict !== '맞음' && hasFeedback(item))
          .map((item) => item.n),
      ),
  );

  function toggle(n: number) {
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(n)) next.delete(n);
      else next.add(n);
      return next;
    });
  }

  return (
    <div className={styles.thread} aria-label={`${set.n}번 질문 대화`}>
      <div className={styles.threadHead}>
        <h3 className={styles.threadTitle}>
          {set.n}. {title}
        </h3>
        <span className={styles.threadMeta}>
          {evaluator}
          {duration !== null && ` · 대화 ${duration}`}
        </span>
      </div>
      {set.items.map((item) => (
        <Turn
          key={item.n}
          set={set}
          item={item}
          evaluator={evaluator}
          isOpen={open.has(item.n)}
          onToggleOpen={() => toggle(item.n)}
          pick={pickOf(item.question)}
          isBusy={isBusy}
          onToggleNext={() => onToggleNext(item.question)}
        />
      ))}
    </div>
  );
}

function Turn({
  set,
  item,
  evaluator,
  isOpen,
  onToggleOpen,
  pick,
  isBusy,
  onToggleNext,
}: {
  set: QaQuestionSet;
  item: QaAnswerItem;
  evaluator: string;
  isOpen: boolean;
  onToggleOpen: () => void;
  pick: QaPickState; // added: 이미 넣어서 못 바꿈 · picked: 골라 둠 · none
  isBusy: boolean;
  onToggleNext: () => void;
}) {
  const heading = itemHeading(set, item, evaluator);
  const time = formatAnswerTime(item.seconds);
  const canOpen = hasFeedback(item);
  const verdictLabel = item.verdict ?? '채점 안 됨';
  // 채점된 답은 tags가 비어 있음 (#201부터 '결론부터 답함'·'근거 없음'은 안 옴). 답이 없을 때만 '답변 없음' · '받아쓰기 실패' ·
  // '평가하지 못함'이 와서, 그때는 '채점 안 됨' 칩 대신 그 칩만 보여 줌
  const showVerdict = item.verdict !== null || item.tags.length === 0;
  const answer = (item.answer ?? '').trim();

  return (
    <>
      <div className={styles.ask}>
        <span className={`${styles.askHead} ${styles[heading.tone]}`}>
          <span className={styles.mini} aria-hidden="true">
            {evaluator.slice(0, 1)}
          </span>
          {heading.text}
        </span>
        <div className={styles.askRow}>
          <p className={styles.bubble}>{item.question}</p>
          <button
            type="button"
            className={`${styles.add} ${pick === 'added' ? styles.addLocked : ''}`}
            aria-pressed={pick !== 'none'}
            aria-label={PICK_LABEL[pick]}
            title={PICK_LABEL[pick]}
            disabled={isBusy || pick === 'added'}
            onClick={onToggleNext}
          >
            {pick === 'none' ? '+' : '✓'}
          </button>
        </div>
      </div>

      <div className={styles.reply}>
        <p
          className={`${styles.bubble} ${styles.replyBubble} ${answer === '' ? styles.replyEmpty : ''}`}
        >
          {answer === '' ? '(답한 말이 없어요)' : answer}
        </p>
        <div className={styles.replyMeta}>
          {!showVerdict ? null : canOpen ? (
            <button
              type="button"
              className={`${styles.chip} ${styles[verdictTone(item.verdict)]} ${
                item.verdict === '모름' || item.verdict === null ? styles.chipPlain : ''
              }`}
              aria-expanded={isOpen}
              onClick={onToggleOpen}
            >
              <span className={styles.chipDot} aria-hidden="true" />
              {verdictLabel}
              <span
                className={`${styles.chevron} ${isOpen ? styles.chevronUp : ''}`}
                aria-hidden="true"
              />
            </button>
          ) : (
            <span
              className={`${styles.chip} ${styles[verdictTone(item.verdict)]} ${
                item.verdict === '모름' || item.verdict === null ? styles.chipPlain : ''
              }`}
            >
              <span className={styles.chipDot} aria-hidden="true" />
              {verdictLabel}
            </span>
          )}
          {item.tags.map((tag) => (
            <span key={tag} className={`${styles.chip} ${styles.neutral} ${styles.chipPlain}`}>
              <span className={styles.chipDot} aria-hidden="true" />
              {tag}
            </span>
          ))}
          {time !== null && <span>{time}</span>}
        </div>
      </div>

      {canOpen && isOpen && <Feedback item={item} />}
    </>
  );
}

// 판정을 펼친 상자. 예시 답은 자료에서 만든 것이라 근거를 같이 보여 줌. 잘한 점 80자 · 아쉬운 점 130자까지 와서 줄바꿈됨
// 자료에 없는 수치가 섞였으면(needs_check) 맨 아래에 확인 안내
function Feedback({ item }: { item: QaAnswerItem }) {
  const good = (item.good ?? '').trim();
  const improve = (item.improve ?? '').trim();
  const better = (item.betterAnswer ?? '').trim();
  return (
    <div className={styles.feedback}>
      {good !== '' && (
        <div className={styles.feedbackPart}>
          <span className={styles.feedbackLabel}>잘한 점</span>
          <p className={styles.feedbackText}>{good}</p>
        </div>
      )}
      {improve !== '' && (
        <div className={styles.feedbackPart}>
          <span className={styles.feedbackLabel}>아쉬운 점</span>
          <p className={styles.feedbackText}>{improve}</p>
        </div>
      )}
      {better !== '' && (
        <div className={styles.feedbackPart}>
          <span className={styles.feedbackLabel}>이렇게 답해 보세요</span>
          <p className={styles.feedbackText}>{better}</p>
          {item.evidence.length > 0 && (
            <ul className={styles.evidence}>
              {item.evidence.map((evidence, index) => (
                <li key={index}>
                  {evidence.source} · “{evidence.quote}”
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {/* 잘한 점 · 아쉬운 점 · 예시 답에 자료에 없는 수치가 섞이면 Q&A가 needs_check를 켬 (#201) */}
      {item.needsCheck === true && (
        <p className={styles.checkNote}>
          자료에서 찾지 못한 수치가 있어요. 발표 전에 자료에서 한 번 더 확인해 주세요.
        </p>
      )}
    </div>
  );
}
