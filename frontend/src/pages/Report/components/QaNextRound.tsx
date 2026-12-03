// pages/Report/components/QaNextRound.tsx — 답하지 못한 질문 · 다음 연습에 다시 나오는 질문 (피그마 v5 qa-threads 아래 두 칸)
// 답하지 못한 질문: 처음엔 모두 체크 안 됨(고르면 체크). 대화의 +로 고른 질문도 이 칸에 체크된 줄로 들어옴
// [다음 회차에 넣기 (n)]를 눌러야 서버에 넣음. 넣은 질문은 체크를 못 품
// 다음 연습에 다시 나오는 질문: 내가 넣은 질문이 있을 때만 보임 (서버가 고른 '틀렸거나 부족했던 질문'도 그때 같이)
import type { QaReport } from '@/types/api';
import { nextRows, questionsToAdd, showsComingBack, type QaPicks } from '../qaReportRules';
import styles from './QaReport.module.css';

interface QaNextRoundProps {
  report: QaReport;
  picks: QaPicks;
  hasAddedNow: boolean;
  isPending: boolean;
  onToggle: (question: string) => void;
  onAdd: (questions: string[]) => void;
}

export function QaNextRound({
  report,
  picks,
  hasAddedNow,
  isPending,
  onToggle,
  onAdd,
}: QaNextRoundProps) {
  const rows = nextRows(report, picks);
  const toAdd = questionsToAdd(rows);
  const isAllAdded = rows.length > 0 && rows.every((row) => row.state === 'added');
  const next = report.comingBack.next;
  const missedCount = report.unanswered.length;

  return (
    <>
      {rows.length > 0 && (
        <div className={styles.missed}>
          <div className={styles.panelHead}>
            <div className={styles.panelText}>
              <h3 className={styles.panelTitle}>
                {missedCount > 0
                  ? `답하지 못한 질문 ${missedCount}개 · 다음 회차에서 다시 연습해요`
                  : `고른 질문 ${rows.length}개 · 다음 회차에서 다시 연습해요`}
              </h3>
              <p className={styles.panelSub}>
                넣으면 다음 질의응답 연습에서 평가위원이 이 질문을 다시 물어봐요.
              </p>
            </div>
            <button
              type="button"
              className={styles.addAll}
              disabled={isPending || toAdd.length === 0}
              onClick={() => onAdd(toAdd)}
            >
              {isAllAdded ? '모두 넣었어요' : `다음 회차에 넣기 (${toAdd.length})`}
            </button>
          </div>
          <ul className={styles.rows}>
            {rows.map((row) => (
              <li key={row.question} className={styles.row}>
                <input
                  type="checkbox"
                  className={styles.check}
                  checked={row.state !== 'none'}
                  disabled={row.state === 'added' || isPending}
                  aria-label={`${row.question} 다음 회차에 넣기`}
                  onChange={() => onToggle(row.question)}
                />
                <span className={styles.rowText}>
                  <span className={styles.rowTitle}>{row.question}</span>
                  <span className={styles.rowSub}>{row.sub}</span>
                </span>
                {row.reason !== null && (
                  <span className={`${styles.chip} ${styles.bad}`}>{row.reason}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {showsComingBack(report.comingBack, hasAddedNow) && (
        <div className={styles.comingBack}>
          <div className={styles.panelHead}>
            <h3 className={styles.panelTitle}>다음 연습에 다시 나오는 질문 {next.length}개</h3>
          </div>
          <ul className={styles.rows}>
            {next.map((item) => (
              <li key={item.question} className={styles.row}>
                <span className={styles.rowText}>
                  <span className={styles.rowTitle}>{item.question}</span>
                  <span className={styles.rowSub}>
                    {[
                      item.reason,
                      item.fromPractice !== null ? `${item.fromPractice}번째 연습` : null,
                    ]
                      .filter((part) => part !== null && part !== '')
                      .join(' · ')}
                  </span>
                </span>
                {item.need !== null && (
                  <span className={`${styles.chip} ${styles.neutral}`}>
                    맞힘 {item.correct ?? 0} / {item.need}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
