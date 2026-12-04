// pages/Report/components/QaNextRound.tsx — 다음 회차에서 다시 질문할 질문 · 다음 연습에 다시 나오는 질문 수 (피그마 v5 qa-threads 아래)
// 다시 질문할 질문: 아직 넣지 않은 답하지 못한 질문(처음엔 체크 안 됨) + 대화의 +로 고른 질문
// [다음 회차에 넣기 (n)]를 눌러야 서버에 넣음. 넣은 질문은 이 칸에서 빠짐
// 그 아래 한 줄: 내가 넣은 질문이 다음 연습에 다시 나온다는 것만 수로 알림 — 질문 목록은 보여 주지 않음 (12/4 QA 15·21번 인서 님)
import type { QaReport } from '@/types/api';
import { addedCount, nextRows, questionsToAdd, type QaPicks } from '../qaReportRules';
import styles from './QaReport.module.css';

interface QaNextRoundProps {
  report: QaReport;
  picks: QaPicks;
  isPending: boolean;
  onToggle: (question: string) => void;
  onAdd: (questions: string[]) => void;
}

export function QaNextRound({ report, picks, isPending, onToggle, onAdd }: QaNextRoundProps) {
  const rows = nextRows(report, picks);
  const toAdd = questionsToAdd(rows);
  const added = addedCount(report, picks);

  return (
    <>
      {rows.length > 0 && (
        <div className={styles.missed}>
          <div className={styles.panelHead}>
            <div className={styles.panelText}>
              <h3 className={styles.panelTitle}>
                {`다음 회차에서 다시 질문할 질문 ${toAdd.length}개`}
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
              {`다음 회차에 넣기 (${toAdd.length})`}
            </button>
          </div>
          <ul className={styles.rows}>
            {rows.map((row) => (
              <li key={row.question} className={styles.row}>
                <input
                  type="checkbox"
                  className={styles.check}
                  checked={row.state === 'picked'}
                  disabled={isPending}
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

      {added > 0 && (
        <p className={styles.comingBack} role="status">
          다음 연습에 질문 {added}개가 다시 나와요
        </p>
      )}
    </>
  );
}
