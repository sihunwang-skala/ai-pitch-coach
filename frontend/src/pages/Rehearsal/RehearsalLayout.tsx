// pages/Rehearsal/RehearsalLayout.tsx — '리포트' 메뉴의 틀 (왼쪽 패널 + 탭: 발표 리포트 · 질의응답 리포트 · 회차 비교)
import { Outlet, useMatch, useNavigate, useParams } from 'react-router';
import { SplitPane, Tabs, type TabItem } from '@/components';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { AttemptSelect } from '@/pages/Report/components/AttemptSelect';
import { paths } from '@/paths';
import { useCompareQuery } from '@/queries/compare';
import type { CompareAttempt } from '@/types/api';
import { parseId } from '@/utils/params';
import { RehearsalSidePanel } from './RehearsalSidePanel';
import styles from './RehearsalLayout.module.css';

// 회차 번호가 가장 큰 회차 = 최근 회차
function findLatestAttempt(attempts: CompareAttempt[]): CompareAttempt | null {
  return attempts.reduce<CompareAttempt | null>(
    (latest, attempt) =>
      latest === null || attempt.attemptNo > latest.attemptNo ? attempt : latest,
    null,
  );
}

export function RehearsalLayout() {
  const params = useParams();
  const navigate = useNavigate();
  const proposalId = parseId(params.proposalId);
  // 주소에 회차가 있으면 발표 리포트, 없으면 회차 비교
  const isReport = params.attemptId !== undefined;
  const isQaReport = useMatch('/proposals/:proposalId/qa-report') !== null;
  const urlAttemptId = parseId(params.attemptId);
  // 최근 회차는 회차 비교 화면에서만 필요 (리포트 화면은 주소에 회차가 있음)
  const { data: compare } = useCompareQuery(proposalId, { enabled: !isReport });

  if (proposalId === null || (isReport && urlAttemptId === null)) return <NotFoundPage />;

  const latestAttempt = compare === undefined ? null : findLatestAttempt(compare.attempts);
  const reportAttemptId = urlAttemptId ?? latestAttempt?.attemptId ?? null;

  const items: TabItem[] = [
    { value: 'report', label: '발표 리포트', disabled: reportAttemptId === null },
    { value: 'qa-report', label: '질의응답 리포트' },
    { value: 'compare', label: '회차 비교' },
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
    <SplitPane left={<RehearsalSidePanel />}>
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
      </div>
      <Outlet />
    </SplitPane>
  );
}
