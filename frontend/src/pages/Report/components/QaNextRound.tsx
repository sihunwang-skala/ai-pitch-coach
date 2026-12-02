// pages/Report/components/QaNextRound.tsx — 답하지 못한 질문 · 다음 연습에 다시 나오는 질문 (피그마 v5 qa-threads 아래 두 칸)
// 답하지 못한 질문: 처음엔 모두 체크 → [다음 회차에 넣기 (n)]로 한꺼번에 넣음. 이미 다음 회차에 나오는 질문은 체크 칸 대신 '넣음'
// 다음 연습에 다시 나오는 질문: Q&A 서버가 정한 것 (틀렸거나 부족했던 질문 · + 버튼으로 넣은 질문). 맞힌 횟수 / 끝나려면 맞힐 횟수
import { useState } from 'react';
import type { QaReport } from '@/types/api';
import { isComingNext, kindLabel } from '../qaReportRules';
import styles from './QaReport.module.css';

interface QaNextRoundProps {
  report: QaReport;
  isPending: boolean;
  onAdd: (questions: string[]) => void;
}

export function QaNextRound({ report, isPending, onAdd }: QaNextRoundProps) {
  // 체크를 푼 질문 (처음엔 모두 체크)
  const [unchecked, setUnchecked] = useState<Set<string>>(() => new Set());
  const notYet = report.unanswered.filter(
    (item) => !isComingNext(report.comingBack, item.question),
  );
  const toAdd = notYet.filter((item) => !unchecked.has(item.question)).map((item) => item.question);
  const next = report.comingBack.next;

  function toggle(question: string) {
    setUnchecked((prev) => {
      const changed = new Set(prev);
      if (changed.has(question)) changed.delete(question);
      else changed.add(question);
      return changed;
    });
  }

  return (
    <>
      {report.unanswered.length > 0 && (
        <div className={styles.missed}>
          <div className={styles.panelHead}>
            <div className={styles.panelText}>
              <h3 className={styles.panelTitle}>
                답하지 못한 질문 {report.unanswered.length}개 · 다음 회차에서 다시 연습해요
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
              {notYet.length === 0 ? '모두 넣었어요' : `다음 회차에 넣기 (${toAdd.length})`}
            </button>
          </div>
          <ul className={styles.rows}>
            {report.unanswered.map((item) => {
              const isAdded = isComingNext(report.comingBack, item.question);
              return (
                <li key={item.question} className={styles.row}>
                  <input
                    type="checkbox"
                    className={styles.check}
                    checked={isAdded || !unchecked.has(item.question)}
                    disabled={isAdded || isPending}
                    aria-label={`${item.question} 다음 회차에 넣기`}
                    onChange={() => toggle(item.question)}
                  />
                  <span className={styles.rowText}>
                    <span className={styles.rowTitle}>{item.question}</span>
                    <span className={styles.rowSub}>
                      {kindLabel(item.kind)}
                      {isAdded && ' · 다음 회차에 넣었어요'}
                    </span>
                  </span>
                  <span className={`${styles.chip} ${styles.bad}`}>{item.reason}</span>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {next.length > 0 && (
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
