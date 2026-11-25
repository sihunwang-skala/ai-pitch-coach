// pages/Rehearsal/RehearsalLayout.tsx — '리포트' 메뉴의 틀 (탭: 발표 리포트 · 질의응답 리포트 · 회차 비교)
import { Navigate, Outlet, useMatch, useNavigate, useParams } from 'react-router';
import { SplitPane, Tabs, type TabItem } from '@/components';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { AttemptSelect } from '@/pages/Report/components/AttemptSelect';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import type { AttemptSummary } from '@/types/api';
import { parseId } from '@/utils/params';
import styles from './RehearsalLayout.module.css';

const MIN_COMPARE_ATTEMPTS = 2; // 회차 비교는 분석이 끝난 회차가 2개부터

// 분석이 끝난 회차 중 회차 번호가 가장 큰 것 = 발표 리포트 탭이 열 회차
function findLatestDone(attempts: AttemptSummary[]): AttemptSummary | null {
  return attempts.reduce<AttemptSummary | null>(
    (latest, attempt) =>
      latest === null || attempt.attemptNo > latest.attemptNo ? attempt : latest,
    null,
  );
}

export function RehearsalLayout() {
  const params = useParams();
  const navigate = useNavigate();
  const proposalId = parseId(params.proposalId);
  // 주소에 회차가 있으면 발표 리포트
  const isReport = params.attemptId !== undefined;
  const isQaReport = useMatch('/proposals/:proposalId/qa-report') !== null;
  const isCompare = !isReport && !isQaReport;
  const urlAttemptId = parseId(params.attemptId);
  // 회차 목록으로 탭을 정함 — 어느 탭에 있든 같은 목록을 봐서, 회차 비교에서도 발표 리포트로 돌아갈 수 있음
  const { data: attempts } = useAttemptsQuery(proposalId ?? 0, { enabled: proposalId !== null });

  if (proposalId === null || (isReport && urlAttemptId === null)) return <NotFoundPage />;

  const doneAttempts = (attempts ?? []).filter((attempt) => attempt.status === 'DONE');
  const latestDone = findLatestDone(doneAttempts);
  // 발표 리포트 탭이 열 회차: 지금 보고 있는 회차 → 없으면 최근에 끝난 회차
  const reportAttemptId = urlAttemptId ?? latestDone?.attemptId ?? null;
  const canCompare = doneAttempts.length >= MIN_COMPARE_ATTEMPTS;

  // 회차 비교로 들어왔는데 끝난 회차가 1개뿐이면 그 회차의 발표 리포트를 보여 줌 (헤더의 '리포트' 메뉴가 회차 비교로 오기 때문)
  // 끝난 회차가 하나도 없으면 회차 비교에 머물러 '아직 연습 회차가 없어요' 안내를 봄
  if (isCompare && attempts !== undefined && !canCompare && latestDone !== null) {
    return <Navigate to={paths.report(proposalId, latestDone.attemptId)} replace />;
  }

  const items: TabItem[] = [
    { value: 'report', label: '발표 리포트', disabled: reportAttemptId === null },
    { value: 'qa-report', label: '질의응답 리포트' },
    // 지금 회차 비교를 보고 있으면 끄지 않음 (선택된 탭이 꺼져 보이지 않게)
    { value: 'compare', label: '회차 비교', disabled: !canCompare && !isCompare },
  ];

  function handleTabChange(value: string) {
    if (proposalId === null) return;
    if (value === 'compare') navigate(paths.compare(proposalId));
    if (value === 'qa-report') navigate(paths.qaReport(proposalId));
    if (value === 'report' && reportAttemptId !== null) {
      navigate(paths.report(proposalId, reportAttemptId));
    }
  }

  return (
    <SplitPane>
      <div className={styles.tabs}>
        <div className={styles.tabList}>
          <Tabs
            items={items}
            value={isReport ? 'report' : isQaReport ? 'qa-report' : 'compare'}
            onChange={handleTabChange}
          />
        </div>
        {/* 발표 리포트 탭에서만: 오른쪽에 회차 고르기 (피그마 v4 탭 줄) */}
        {isReport && urlAttemptId !== null && (
          <AttemptSelect proposalId={proposalId} attemptId={urlAttemptId} />
        )}
        {/* 회차 비교를 못 여는 이유 — 꺼진 탭만 보면 왜인지 알 수 없어서 */}
        {attempts !== undefined && !canCompare && (
          <p className={styles.hint}>회차 비교는 발표를 2번 분석한 뒤부터 볼 수 있어요</p>
        )}
      </div>
      <Outlet />
    </SplitPane>
  );
}
