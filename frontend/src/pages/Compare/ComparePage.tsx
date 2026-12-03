// pages/Compare/ComparePage.tsx — 회차 비교 화면
// 서버가 회차별 숫자(rounds · targets)를 주면 피그마 v4 모양(두 회차 고르기 · 꺾은선 · 지표 카드),
// 아직 안 주면 예전 모양(회차별 지표 표 · 점수 막대 · 코칭 포인트)을 보여 줌
import { useNavigate, useParams } from 'react-router';
import { Button, Card, Toast } from '@/components';
import { CompareSkeleton } from './components/CompareSkeleton';
import { useToast } from '@/hooks/useToast';
import { paths } from '@/paths';
import { useCompareQuery } from '@/queries/compare';
import { parseId } from '@/utils/params';
import { CoachingPoints } from './components/CoachingPoints';
import { CompareBoard } from './components/CompareBoard';
import { MetricTable } from './components/MetricTable';
import { ScoreChart } from './components/ScoreChart';
import { SingleRoundView } from './components/SingleRoundView';
import { COMPARE_NOTICE, getCompareState } from './compareState';
import { formatAttemptNo, toMetricText } from './metricText';
import styles from './ComparePage.module.css';

const COPIED_MESSAGE = '회차별 지표를 복사했어요';
const COPY_FAILED_MESSAGE = '복사하지 못했어요';
const RETRY_NOT_READY_MESSAGE = '다시 연습은 준비 중이에요';

// 주소가 잘못된 경우(proposalId가 숫자가 아님)는 바깥 틀(RehearsalLayout)이 없는 화면으로 처리함
export function ComparePage() {
  const proposalId = parseId(useParams().proposalId);
  const navigate = useNavigate();
  const { toast, showToast } = useToast();
  const { data: compare, error, isPending } = useCompareQuery(proposalId);

  if (proposalId === null) return null;
  if (isPending) return <CompareSkeleton />; // 도는 표시 대신 회색 자리
  if (error) return <p className={styles.error}>{error.message}</p>;

  const { attempts, metrics, coachingPoints, rounds, targets } = compare;
  const state = getCompareState(attempts);

  // 피그마 v4 모양 — 서버가 회차별 숫자를 줄 때
  if (rounds !== undefined && targets !== undefined && rounds.length > 0) {
    if (rounds.length === 1) {
      const only = rounds[0];
      return (
        <SingleRoundView
          round={only}
          targets={targets}
          onOpenReport={() => navigate(paths.report(proposalId, only.attemptId))}
        />
      );
    }
    return <CompareBoard rounds={rounds} targets={targets} />;
  }

  // 회차가 없거나 1개뿐이면 표 대신 안내만 보여 줌
  if (state !== 'READY') {
    return (
      <section className={styles.panel}>
        <h1 className={styles.title}>회차 비교</h1>
        <p className={styles.notice}>{COMPARE_NOTICE[state]}</p>
      </section>
    );
  }

  const first = attempts[0];
  const last = attempts[attempts.length - 1];

  function handleSelectAttempt(attemptId: number) {
    if (proposalId === null) return;
    navigate(paths.report(proposalId, attemptId));
  }

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(toMetricText(attempts, metrics));
      showToast(COPIED_MESSAGE);
    } catch {
      showToast(COPY_FAILED_MESSAGE);
    }
  }

  return (
    <>
      {/* 리포트 머리(RehearsalLayout, 피그마 v3) 아래 흰 카드 하나에 담음 — 아래 줄(복사·다시 연습)은 카드 맨 아래 */}
      <section className={styles.panel}>
        <div>
          <h1 className={styles.title}>회차 비교</h1>
          <p className={styles.sub}>
            {first.attemptNo}~{last.attemptNo}회차 · 같은 자료·평가 기준으로 비교
          </p>
        </div>
        <div className={styles.cards}>
          <Card title="회차별 지표">
            <MetricTable attempts={attempts} metrics={metrics} />
          </Card>
          <Card title="발표 점수 추이">
            <ScoreChart attempts={attempts} onSelect={handleSelectAttempt} />
          </Card>
        </div>
        <Card title="다음 회차 코칭 포인트">
          <CoachingPoints points={coachingPoints} />
        </Card>
        <footer className={styles.panelFooter}>
          <span>{formatAttemptNo(last)}까지 비교</span>
          <div className={styles.footerActions}>
            <Button variant="outline" onClick={handleCopy}>
              복사
            </Button>
            {/* 코칭 포인트를 들고 발표 준비 화면으로 가는 동작은 중간점검 이후 */}
            <Button variant="primary" onClick={() => showToast(RETRY_NOT_READY_MESSAGE)}>
              이 보완점으로 다시 연습
            </Button>
          </div>
        </footer>
      </section>
      {toast !== null && <Toast message={toast} />}
    </>
  );
}
