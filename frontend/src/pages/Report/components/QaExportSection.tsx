// pages/Report/components/QaExportSection.tsx — 내보낼 문서(PDF·그림)의 '질의응답 리포트' 칸 (수정사항 #32)
// 화면의 질의응답 리포트(QaReportView)는 눌러서 펼치는 대화라 종이에 맞지 않음 → 펼친 모양 그대로 정적으로 그림
// 위에서부터: 전체 수 → 평가위원별 요약 → 질문별 판정·피드백 → 답하지 못한 질문
import type { QaReport } from '@/types/api';
import {
  evaluatorCountsText,
  evaluatorName,
  evaluatorTone,
  setStatusTone,
  verdictCountTone,
  verdictCounts,
  verdictTone,
  totalQuestions,
  kindLabel,
  formatAnswerTime,
  type QaTone,
} from '../qaReportRules';
import { filled, qaItemHead, qaPracticeLabel, type QaExport } from '../exportRules';
import styles from './QaExportSection.module.css';

interface QaExportSectionProps {
  qa: QaExport;
}

export function QaExportSection({ qa }: QaExportSectionProps) {
  const { report } = qa;
  const avg = formatAnswerTime(report.summary.avgSeconds);
  return (
    <section className={styles.card}>
      <header className={styles.head}>
        <h2 className={styles.cardTitle}>질의응답 리포트</h2>
        <p className={styles.note}>{qaPracticeLabel(qa)}</p>
      </header>

      {/* 이번 질의응답 전체 */}
      <ul className={styles.counts}>
        <li className={styles.count}>
          <span className={styles.countLabel}>전체 질문</span>
          <strong className={styles.countValue}>{totalQuestions(report.summary)}</strong>
        </li>
        {verdictCounts(report.summary).map(({ verdict, count }) => (
          <li key={verdict} className={`${styles.count} ${toneClass(verdictCountTone(verdict))}`}>
            <span className={styles.countLabel}>{verdict}</span>
            <strong className={styles.countValue}>{count}</strong>
          </li>
        ))}
        {avg !== null && (
          <li className={styles.count}>
            <span className={styles.countLabel}>평균 답변</span>
            <strong className={styles.countValue}>{avg}</strong>
          </li>
        )}
      </ul>

      {report.evaluators.length > 0 && <Evaluators report={report} />}
      {report.sets.length > 0 && <Sets report={report} />}

      {report.unanswered.length > 0 && (
        <div className={styles.block}>
          <h3 className={styles.blockTitle}>답하지 못한 질문 {report.unanswered.length}개</h3>
          <ul className={styles.plainList}>
            {report.unanswered.map((item, index) => (
              <li key={`${item.question}-${index}`} className={styles.text}>
                {item.question}{' '}
                <span className={styles.sub}>
                  ({kindLabel(item.kind)} · {item.reason})
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

// 평가위원별 요약 — 판정 · 질문 수 · 잘한 점 · 아쉬운 점
function Evaluators({ report }: { report: QaReport }) {
  return (
    <div className={styles.block}>
      <h3 className={styles.blockTitle}>평가위원별</h3>
      <ul className={styles.evaluators}>
        {report.evaluators.map((card) => (
          <li key={card.key} className={styles.evaluator}>
            <div className={styles.row}>
              <strong className={styles.name}>{card.name}</strong>
              <span className={`${styles.chip} ${toneClass(evaluatorTone(card.verdict))}`}>
                {card.verdict}
              </span>
            </div>
            <p className={styles.sub}>{evaluatorCountsText(card)}</p>
            {card.good.map((text) => (
              <p key={`good-${text}`} className={styles.text}>
                <span className={styles.good}>잘한 점</span> {text}
              </p>
            ))}
            {card.improve.map((text) => (
              <p key={`improve-${text}`} className={styles.text}>
                <span className={styles.improve}>아쉬운 점</span> {text}
              </p>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}

// 질문별 판정·피드백 — 묶음(처음 질문 + 꼬리질문·끼어들기)마다 한 덩어리. 종이에서 묶음이 쪽 사이로 잘리지 않게
function Sets({ report }: { report: QaReport }) {
  return (
    <div className={styles.block}>
      <h3 className={styles.blockTitle}>질문별 판정</h3>
      <ol className={styles.sets}>
        {report.sets.map((set, index) => (
          <li key={set.n} className={styles.set}>
            <div className={styles.row}>
              <strong className={styles.name}>
                {index + 1}. {evaluatorName(report, set.evaluator)}
              </strong>
              <span className={`${styles.chip} ${toneClass(setStatusTone(set.status))}`}>
                {set.status}
              </span>
            </div>
            {set.items.map((item) => {
              const good = filled(item.good);
              const improve = filled(item.improve);
              const better = filled(item.betterAnswer);
              return (
                <div
                  key={item.n}
                  className={`${styles.item} ${item.kind === 'question' ? '' : styles.followup}`}
                >
                  <p className={`${styles.itemHead} ${toneClass(verdictTone(item.verdict))}`}>
                    {qaItemHead(item)}
                  </p>
                  <p className={styles.question}>{item.question}</p>
                  {filled(item.answer) !== null && (
                    <p className={styles.text}>
                      <span className={styles.sub}>내 답</span> {item.answer}
                    </p>
                  )}
                  {good !== null && (
                    <p className={styles.text}>
                      <span className={styles.good}>잘한 점</span> {good}
                    </p>
                  )}
                  {improve !== null && (
                    <p className={styles.text}>
                      <span className={styles.improve}>아쉬운 점</span> {improve}
                    </p>
                  )}
                  {better !== null && (
                    <p className={styles.text}>
                      <span className={styles.sub}>예시 답</span> {better}
                    </p>
                  )}
                </div>
              );
            })}
          </li>
        ))}
      </ol>
    </div>
  );
}

function toneClass(tone: QaTone): string {
  return styles[tone];
}
