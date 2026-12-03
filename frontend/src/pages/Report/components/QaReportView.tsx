// pages/Report/components/QaReportView.tsx — 질의응답 리포트 (다 만든 리포트, 피그마 v5 '리포트 · 질의응답 리포트')
// 위에서부터: 평가위원별로 보면 → 이번 질의응답 전체 → 질문과 꼬리질문(왼쪽 목록 · 오른쪽 대화) → 답하지 못한 질문 → 다음 연습에 다시 나오는 질문
import { useState } from 'react';
import { Toast } from '@/components';
import { useToast } from '@/hooks/useToast';
import { useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router';
import { queryKeys } from '@/api/queryKeys';
import { paths } from '@/paths';
import { useNextQaRoundMutation } from '@/queries/qaReport';
import type { QaComingBack, QaEvaluatorCard, QaReport } from '@/types/api';
import {
  afterAdd,
  evaluatorBadge,
  evaluatorCountsText,
  evaluatorTone,
  NO_PICKS,
  togglePick,
  totalQuestions,
  verdictCountTone,
  verdictCounts,
  type QaPicks,
  type QaTone,
} from '../qaReportRules';
import { QaNextRound } from './QaNextRound';
import { QaThreads } from './QaThreads';
import styles from './QaReport.module.css';

interface QaReportViewProps {
  proposalId: number;
  report: QaReport;
  readOnly?: boolean; // 지난 연습 — [+]·다음 연습에 넣기를 끔 (다음 연습 질문은 마지막 연습에서만 고름)
}

export function QaReportView({
  proposalId,
  report: givenReport,
  readOnly = false,
}: QaReportViewProps) {
  // 바뀐 '다음에 나오는 질문'은 캐시의 리포트에 바로 들어감 (queries/qaReport)
  const nextRound = useNextQaRoundMutation(proposalId);
  const queryClient = useQueryClient();
  const { toast, showToast } = useToast();
  // + 버튼 · 체크 칸은 고르기만 함. [다음 회차에 넣기]를 눌러야 서버에 넣고, 넣은 질문은 더는 못 뺌
  const [picks, setPicks] = useState<QaPicks>(NO_PICKS);
  // 넣은 뒤 서버가 준 '다음에 나오는 질문'. 캐시는 마지막 연습 리포트만 바뀌어서, 종료 직후 연 리포트(talkId·practice)에서도 바로 보이게 여기 둠
  const [comingBack, setComingBack] = useState<QaComingBack | null>(null);
  const report: QaReport = comingBack === null ? givenReport : { ...givenReport, comingBack };
  const hasAddedNow = picks.added.length > 0; // 이 화면에서 넣었는지 — '다시 나오는 질문' 칸을 보여 줌

  function toggleQuestion(question: string) {
    setPicks((current) => togglePick(report, current, question));
  }

  // 실패 문구는 서버 것 그대로 (409 QA_TALK_GONE: 서버가 다시 켜져 이 연습을 잊음 — 피그마 토스트)
  function addToNextRound(questions: string[]) {
    if (nextRound.isPending || questions.length === 0) return;
    nextRound.mutate(
      { add: questions, remove: [] },
      {
        onSuccess: (next) => {
          setComingBack(next);
          setPicks((current) => afterAdd(current, questions)); // 넣은 줄은 그 자리에 넣은 상태로 남음
          showToast(`${questions.length}개를 다음 연습에 넣었어요`);
        },
        onError: (error) => showToast(error.message),
      },
    );
  }

  return (
    <div className={styles.page}>
      <section className={styles.card} aria-labelledby="qa-evaluators-title">
        <CardHead id="qa-evaluators-title" title="평가위원별로 보면" />
        <div className={styles.evaluatorGrid}>
          {report.evaluators.map((evaluator) => (
            <EvaluatorCard key={evaluator.key} evaluator={evaluator} />
          ))}
        </div>
      </section>

      {/* 피그마 v5 수정본: 제목 옆 답변 수 글과 평균 답변 시간 칸을 빼고, 맨 앞에 바탕 없는 '전체 질문' */}
      <section className={`${styles.card} ${styles.totalsCard}`} aria-labelledby="qa-totals-title">
        <div className={styles.cardHead}>
          <h2 id="qa-totals-title" className={`${styles.cardTitle} ${styles.cardTitleSmall}`}>
            이번 질의응답 전체
          </h2>
        </div>
        <dl className={styles.totals}>
          <Total label="전체 질문" value={totalQuestions(report.summary)} unit="개" />
          {verdictCounts(report.summary).map(({ verdict, count }) => (
            <Total
              key={verdict}
              label={verdict}
              value={count}
              unit="개"
              tone={verdictCountTone(verdict)}
            />
          ))}
        </dl>
      </section>

      <section className={styles.card} aria-labelledby="qa-threads-title">
        <QaThreads
          report={report}
          titleId="qa-threads-title"
          picks={picks}
          isBusy={readOnly || nextRound.isPending}
          onToggleNext={toggleQuestion}
        />
        <QaNextRound
          report={report}
          picks={picks}
          hasAddedNow={hasAddedNow}
          isPending={readOnly || nextRound.isPending}
          onToggle={toggleQuestion}
          onAdd={addToNextRound}
        />
        {readOnly && (
          <p className={styles.readOnlyNote}>
            <Link
              to={paths.qaReport(proposalId)}
              onClick={() =>
                queryClient.removeQueries({ queryKey: queryKeys.qaReport(proposalId), exact: true })
              }
            >
              최신 리포트에서 다음 연습 질문 고르기
            </Link>
          </p>
        )}
      </section>
      {toast !== null && <Toast message={toast} />}
    </div>
  );
}

// 카드 제목 (피그마 v5 수정본: 제목 옆 가는 선 없음)
export function CardHead({ id, title }: { id: string; title: string }) {
  return (
    <div className={styles.cardHead}>
      <h2 id={id} className={styles.cardTitle}>
        {title}
      </h2>
    </div>
  );
}

// 숫자 칸. tone이 없으면 바탕 없이 검은 숫자 ('전체 질문')
function Total({
  label,
  value,
  unit,
  tone,
}: {
  label: string;
  value: number;
  unit: string;
  tone?: QaTone;
}) {
  return (
    <div
      className={
        tone === undefined
          ? `${styles.total} ${styles.totalPlain}`
          : `${styles.total} ${styles[tone]}`
      }
    >
      <dt className={styles.totalLabel}>{label}</dt>
      <dd className={styles.totalValue}>
        <span className={styles.totalNumber}>{value}</span>
        {unit}
      </dd>
    </div>
  );
}

// 위원 카드: 두 글자 동그라미 · 이름 · 판정, 질문 수, 잘한 점 / 아쉬운 점 (둘 다 없으면 상자 없음 — 피그마 '평가하지 못함')
function EvaluatorCard({ evaluator }: { evaluator: QaEvaluatorCard }) {
  const hasGood = evaluator.good.length > 0;
  const hasImprove = evaluator.improve.length > 0;
  return (
    <article className={styles.evaluator}>
      <div className={styles.evaluatorHead}>
        <span className={styles.badge} aria-hidden="true">
          {evaluatorBadge(evaluator.key, evaluator.name)}
        </span>
        <h3 className={styles.evaluatorName}>{evaluator.name}</h3>
        <span className={`${styles.evaluatorVerdict} ${styles[evaluatorTone(evaluator.verdict)]}`}>
          {evaluator.verdict}
        </span>
      </div>
      <p className={styles.evaluatorCounts}>{evaluatorCountsText(evaluator)}</p>
      {(hasGood || hasImprove) && (
        <div className={styles.points}>
          {hasGood && <PointGroup label="잘한 점" tone="good" points={evaluator.good} />}
          {hasGood && hasImprove && <span className={styles.pointDivider} aria-hidden="true" />}
          {hasImprove && <PointGroup label="아쉬운 점" tone="warn" points={evaluator.improve} />}
        </div>
      )}
    </article>
  );
}

function PointGroup({ label, tone, points }: { label: string; tone: QaTone; points: string[] }) {
  return (
    <div className={`${styles.pointGroup} ${styles[tone]}`}>
      <span className={styles.pointLabel}>{label}</span>
      <ul className={styles.pointList}>
        {points.map((point, index) => (
          <li key={index} className={styles.point}>
            {point}
          </li>
        ))}
      </ul>
    </div>
  );
}
