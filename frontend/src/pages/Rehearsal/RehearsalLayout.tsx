// pages/Rehearsal/RehearsalLayout.tsx — '제안 발표 준비' 단계의 틀 (왼쪽 패널 + 하위 탭 + 각 탭 화면)
import { Outlet, useNavigate, useParams } from 'react-router';
import { SplitPane, Tabs, type TabItem } from '@/components';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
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
  const presentationId = parseId(params.presentationId);
  // 주소에 회차가 있으면 발표 리포트, 없으면 회차 비교
  const isReport = params.attemptId !== undefined;
  const urlAttemptId = parseId(params.attemptId);
  // 최근 회차는 회차 비교 화면에서만 필요 (리포트 화면은 주소에 회차가 있음)
  const { data: compare } = useCompareQuery(presentationId, { enabled: !isReport });

  if (presentationId === null || (isReport && urlAttemptId === null)) return <NotFoundPage />;

  const latestAttempt = compare === undefined ? null : findLatestAttempt(compare.attempts);
  const reportAttemptId = urlAttemptId ?? latestAttempt?.attemptId ?? null;

  const items: TabItem[] = [
    { value: 'report', label: '발표 리포트', disabled: reportAttemptId === null },
    { value: 'followup', label: '꼬리질문 리포트', disabled: true }, // 중간점검 이후
    { value: 'compare', label: '회차 비교' },
  ];

  function handleTabChange(value: string) {
    if (presentationId === null) return;
    if (value === 'compare') navigate(paths.compare(presentationId));
    if (value === 'report' && reportAttemptId !== null) {
      navigate(paths.report(presentationId, reportAttemptId));
    }
  }

  return (
    <SplitPane left={<RehearsalSidePanel />}>
      <div className={styles.tabs}>
        <Tabs items={items} value={isReport ? 'report' : 'compare'} onChange={handleTabChange} />
      </div>
      <Outlet />
    </SplitPane>
  );
}
