// pages/Rehearsal/RehearsalLayout.tsx — '리포트' 메뉴의 틀 (탭: 발표 리포트 · 질의응답 리포트 · 회차 비교)
// 피그마 v3: 짙은 배경 머리(제안 이름 칩 · '리포트' · 설명) 아래 탭 줄 — 왼쪽 탭, 오른쪽 [회차 고르기][내보내기][다시 연습하기 →]
import { useState } from 'react';
import {
  Navigate,
  Outlet,
  useLocation,
  useMatch,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router';
import { PageHero, Tabs, type TabItem } from '@/components';
import { CompareSkeleton } from '@/pages/Compare/components/CompareSkeleton';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { AttemptSelect } from '@/pages/Report/components/AttemptSelect';
import { ExportDialog } from '@/pages/Report/components/ExportDialog';
import { QaPracticeSelect } from '@/pages/Report/components/QaPracticeSelect';
import { paths } from '@/paths';
import { parseQaReportTarget } from '@/lib/qaReportTarget';
import { useAttemptsQuery } from '@/queries/attempts';
import { useProposalHomeQuery } from '@/queries/proposals';
import {
  useQaReportHistoryQuery,
  useQaReportQuery,
  useQaReportSync,
  useSavedQaReportQuery,
} from '@/queries/qaReport';
import type { QaExport } from '@/pages/Report/exportRules';
import type { AttemptSummary } from '@/types/api';
import { parseId } from '@/utils/params';
import styles from './RehearsalLayout.module.css';

const MIN_COMPARE_ATTEMPTS = 2; // 회차 비교는 분석이 끝난 회차가 2개부터
const COMPARE_HINT = '회차 비교는 발표를 2번 분석한 뒤부터 볼 수 있어요';
const QA_REPORT_HINT = '질의응답 리포트는 질의응답을 연습한 뒤부터 볼 수 있어요';
// 회차 비교 탭을 직접 눌러서 왔다는 표시 (주소에는 안 보이고 브라우저 방문 기록에 실림)
const FROM_TAB = { fromTab: true };

// 회차 번호가 가장 큰 것
function findLatest(attempts: AttemptSummary[]): AttemptSummary | null {
  return attempts.reduce<AttemptSummary | null>(
    (latest, attempt) =>
      latest === null || attempt.attemptNo > latest.attemptNo ? attempt : latest,
    null,
  );
}

export function RehearsalLayout() {
  const params = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const proposalId = parseId(params.proposalId);
  // 주소에 회차가 있으면 발표 리포트
  const isReport = params.attemptId !== undefined;
  const isQaReport = useMatch('/proposals/:proposalId/qa-report') !== null;
  const isCompare = !isReport && !isQaReport;
  const urlAttemptId = parseId(params.attemptId);
  const [isExportOpen, setIsExportOpen] = useState(false);
  // 질의응답 리포트 탭을 끌지: 질의응답을 한 번도 안 했으면 발표 리포트 탭처럼 끔 (12/4 인서 님)
  // 1) 제안 홈의 qaPracticed(저장된 질의응답 리포트가 있는지, DB만 봄)가 true면 켬
  // 2) false여도 첫 연습을 마치고 리포트를 안 열었으면 아직 저장 전일 수 있음 → Q&A 리포트를 한 번 받아 봄
  //    (받으면 서버가 저장하고 홈 값도 다시 받음, 홈 화면과 같은 방법). 연습이 없다(NONE)고 확인될 때만 끔 (#421 지원 님)
  //    리포트 틀에 들어올 때마다 새로 받음(staleTime 0) — 연습을 막 끝내고 왔을 수 있어서
  const { data: home } = useProposalHomeQuery(proposalId ?? 0, {
    enabled: proposalId !== null,
  });
  const { noPractice: noQaPractice } = useQaReportSync(
    proposalId ?? 0,
    proposalId !== null && home?.qaPracticed === false && !isQaReport,
    { staleTime: 0 },
  );
  // 회차 목록으로 탭을 정함 — 어느 탭에 있든 같은 목록을 봐서, 회차 비교에서도 발표 리포트로 돌아갈 수 있음
  const { data: attempts, isError: isAttemptsError } = useAttemptsQuery(proposalId ?? 0, {
    enabled: proposalId !== null,
  });
  // 질의응답 리포트 탭: 오른쪽에 'N번째 연습'을 보여 주려고 화면과 같은 캐시를 봄 (피그마 v5 select.round)
  // 다른 탭에서는 내보내기 창을 열 때만 받음 (창의 '질의응답 리포트' 항목 — Q&A 서버를 탭마다 부르지 않게)
  const qaTarget = isQaReport ? parseQaReportTarget(location.search) : undefined;
  const {
    data: qaReport,
    isPending: qaPending,
    isError: isQaReportError,
  } = useQaReportQuery(proposalId ?? 0, {
    enabled: (isQaReport || isExportOpen) && proposalId !== null && qaTarget !== null,
    target: qaTarget ?? undefined,
  });
  // 질의응답 리포트 탭: 저장해 둔 연습 목록 → 날짜로 고르기. 마지막 연습 상태와 상관없이 받음
  // (마지막 연습이 채점 중·실패여도 지난 연습은 볼 수 있게, #263 인서 님 1)
  const [searchParams] = useSearchParams();
  const pickedQaReportId =
    qaTarget === undefined ? parseId(searchParams.get('report') ?? undefined) : null;
  // 목록을 다시 받을 때: 마지막 연습의 상태·끝난 시각이 바뀌면 (연습 번호는 발표가 바뀌면 1부터 다시라 안 씀, #263 인서 님 2)
  const latestQaKey =
    qaReport === undefined ? null : `${qaReport.status}:${qaReport.report?.practicedAt ?? ''}`;
  const { data: qaHistory } = useQaReportHistoryQuery(proposalId ?? 0, latestQaKey, {
    enabled:
      isQaReport &&
      proposalId !== null &&
      qaTarget !== null &&
      (qaReport !== undefined || isQaReportError),
  });
  // 고른 지난 연습의 리포트 — 화면(QaReportPage)과 같은 캐시. 질의응답 탭에서 고른 연습을 내보냄
  const { data: savedQaReport, isPending: savedQaPending } = useSavedQaReportQuery(
    proposalId ?? 0,
    isQaReport ? pickedQaReportId : null,
  );
  // 저장된 연습을 골랐으면 그 연습, 아니면 위에서 조회한 종료 접수 연습 또는 마지막 연습을 내보냄
  // 끝난 시각은 목록의 한국 시각을 먼저 (리포트의 시각은 UTC라 exportRules가 바꿔 씀)
  const pickedHistory = qaHistory?.find((item) => item.reportId === pickedQaReportId);
  const qaExport: QaExport | null =
    isQaReport && pickedQaReportId !== null
      ? savedQaReport?.report == null
        ? null
        : {
            report: savedQaReport.report,
            practicedAt: pickedHistory?.practicedAt ?? savedQaReport.report.practicedAt ?? null,
          }
      : qaReport?.status === 'READY' && qaReport.report !== null
        ? { report: qaReport.report, practicedAt: qaReport.report.practicedAt ?? null }
        : null;

  if (proposalId === null || (isReport && urlAttemptId === null) || qaTarget === null) {
    return <NotFoundPage />;
  }

  const doneAttempts = (attempts ?? []).filter((attempt) => attempt.status === 'DONE');
  // 발표 리포트를 열 수 있는 회차 = 끝났거나 분석 중인 회차 (분석 중이면 '리포트 만드는 중' 화면)
  // 올리는 중(UPLOADING)은 빼요 — 올리다 그만둔 회차가 남아 있을 수 있어서
  const latestReport = findLatest(
    (attempts ?? []).filter(
      (attempt) => attempt.status === 'DONE' || attempt.status === 'ANALYZING',
    ),
  );
  // 발표 리포트 탭이 열 회차: 지금 보고 있는 회차 → 없으면 가장 최근 회차 (분석 중이어도)
  const reportAttemptId = urlAttemptId ?? latestReport?.attemptId ?? null;
  // 내보낼 회차는 분석이 끝난 회차여야 함 (분석 중인 회차는 내보낼 리포트가 없음 — #174 승민 님)
  // 보고 있는 회차가 끝난 회차면 그 회차, 아니면(분석 중인 회차를 보는 중 · 다른 탭) 가장 최근에 끝난 회차
  const isViewingDone = doneAttempts.some((attempt) => attempt.attemptId === urlAttemptId);
  const exportAttemptId = isViewingDone
    ? urlAttemptId
    : (findLatest(doneAttempts)?.attemptId ?? null);
  const canCompare = doneAttempts.length >= MIN_COMPARE_ATTEMPTS;
  // 내보낼 것이 하나라도 있으면 [내보내기] — 끝난 발표 회차, 또는 (질의응답 탭에서) 다 만든 질의응답 리포트
  // 다른 탭에서는 질의응답 리포트를 창을 열 때 받으므로, 끝난 회차가 있어야 열 수 있음
  // 질의응답 탭에서는 보고 있는 연습을 받을 때까지 기다림 (받기 전에 열면 창이 발표 리포트를 골라 둠)
  const qaLoading = isQaReport && (pickedQaReportId === null ? qaPending : savedQaPending);
  const canExport = !qaLoading && (exportAttemptId !== null || (isQaReport && qaExport !== null));
  const exportHint = isQaReport
    ? '다 만든 질의응답 리포트나 분석이 끝난 회차가 있어야 내보낼 수 있어요'
    : '분석이 끝난 회차가 있어야 내보낼 수 있어요';
  // 끝난 회차가 1개면 회차 비교 탭을 눌러 '비교하려면 한 번 더' 화면(피그마 '회차 비교 (회차 1개)')을 볼 수 있음
  const canOpenCompare = doneAttempts.length >= 1;
  const cameFromTab = (location.state as { fromTab?: boolean } | null)?.fromTab === true;
  const staysOnSingle = canOpenCompare && cameFromTab;

  // 회차 비교로 들어왔는데 끝난 회차가 2개가 안 되면 가장 최근 회차의 발표 리포트를 보여 줌 (헤더의 '리포트' 메뉴가 회차 비교로 오기 때문)
  // 첫 회차가 분석 중이면 '리포트 만드는 중'으로 감. 열 회차가 하나도 없으면 회차 비교에 머물러 '아직 연습 회차가 없어요' 안내를 봄
  // 단, 끝난 회차가 1개일 때 회차 비교 탭을 직접 눌렀으면 보내지 않음
  if (
    isCompare &&
    attempts !== undefined &&
    !canCompare &&
    latestReport !== null &&
    !staysOnSingle
  ) {
    return <Navigate to={paths.report(proposalId, latestReport.attemptId)} replace />;
  }

  const items: TabItem[] = [
    { value: 'report', label: '발표 리포트', disabled: reportAttemptId === null },
    // 질의응답 연습이 없다고 확인됐을 때만 끔. 확인 전·확인 실패면 켜 둠, 지금 질의응답 리포트를 보고 있으면 끄지 않음
    {
      value: 'qa-report',
      label: '질의응답 리포트',
      disabled: noQaPractice,
      title: noQaPractice ? QA_REPORT_HINT : undefined,
    },
    // 지금 회차 비교를 보고 있으면 끄지 않음 (선택된 탭이 꺼져 보이지 않게)
    {
      value: 'compare',
      label: '회차 비교',
      disabled: !canOpenCompare && !isCompare,
      // 꺼진 탭만 보면 왜인지 알 수 없어서, 마우스를 올리면 이유를 보여 줌
      title: attempts !== undefined && !canOpenCompare ? COMPARE_HINT : undefined,
    },
  ];
  // 회차 비교로 들어왔는데 회차 목록을 아직 못 받았으면, 발표 리포트로 보낼지 모르니 비교 화면을 그리지 않고 기다림
  // (목록 요청이 실패하면 기다리지 않고 회차 비교 화면을 그대로 보여 줌)
  const isWaitingAttempts = isCompare && attempts === undefined && !isAttemptsError;

  function handleTabChange(value: string) {
    if (proposalId === null) return;
    if (value === 'compare') navigate(paths.compare(proposalId), { state: FROM_TAB });
    if (value === 'qa-report') navigate(paths.qaReport(proposalId));
    if (value === 'report' && reportAttemptId !== null) {
      navigate(paths.report(proposalId, reportAttemptId));
    }
  }

  // 탭 줄 오른쪽 큰 버튼: 지금 탭에서 이어서 할 연습 (피그마 button.practice-again)
  const nextAttemptNo = Math.max(0, ...(attempts ?? []).map((attempt) => attempt.attemptNo)) + 1;
  const practice = isQaReport
    ? { label: '질의응답 다시 연습하기', path: paths.qa(proposalId) }
    : isCompare
      ? {
          // 비교할 회차가 있으면 '다음 회차', 아직 1개뿐이면 몇 회차인지 (피그마 v4)
          label: canCompare ? '다음 회차 연습하기' : `${nextAttemptNo}회차 연습하기`,
          path: paths.rehearsal(proposalId),
        }
      : { label: '다시 발표 연습하기', path: paths.rehearsal(proposalId) };

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="리포트"
      subtitle="발표 리포트 · 질의응답 리포트 · 회차 비교를 탭으로 나눠 봐요."
    >
      <div className={styles.tabs}>
        <div className={styles.tabList}>
          <Tabs
            tone="dark"
            items={items}
            value={isReport ? 'report' : isQaReport ? 'qa-report' : 'compare'}
            onChange={handleTabChange}
          />
        </div>
        <div className={styles.actions}>
          {/* 발표 리포트 탭에서만: 회차 고르기 */}
          {isReport && urlAttemptId !== null && (
            <AttemptSelect tone="dark" proposalId={proposalId} attemptId={urlAttemptId} />
          )}
          {/* 질의응답 리포트 탭: 연습 고르기 — 끝난 날짜·시각으로, 지난 연습도 볼 수 있음 */}
          {isQaReport && qaHistory !== undefined && qaHistory.length > 0 && (
            <QaPracticeSelect
              proposalId={proposalId}
              history={qaHistory}
              reportId={pickedQaReportId}
              target={qaTarget ?? undefined}
            />
          )}
          {/* 내보내기 — 질의응답 리포트 탭에서는 보고 있는 연습을 골라 둔 채로 엶 (수정사항 #32) */}
          <button
            type="button"
            className={styles.glassButton}
            disabled={!canExport}
            title={canExport ? undefined : exportHint}
            onClick={() => setIsExportOpen(true)}
          >
            내보내기
          </button>
          {/* 끝난 질의응답 연습이 없으면 본문의 [질의응답 연습하기]만 (피그마 NONE) */}
          {!(isQaReport && qaReport?.status === 'NONE') && (
            <button
              type="button"
              className={styles.practiceButton}
              onClick={() => navigate(practice.path)}
            >
              {practice.label} →
            </button>
          )}
        </div>
      </div>
      {/* 회차 비교 탭이 회차 목록을 기다리는 동안 도는 표시 대신 회차 비교 회색 자리 (isWaitingAttempts는 회차 비교에서만 참,
          발표·질의응답 리포트의 받는 중은 각 화면이 그림 — #349 지원 님) */}
      {isWaitingAttempts ? <CompareSkeleton /> : <Outlet />}
      {isExportOpen && canExport && (
        <ExportDialog
          proposalId={proposalId}
          fromCompare={isCompare}
          fromQa={isQaReport}
          attemptId={exportAttemptId}
          doneAttempts={doneAttempts}
          qa={qaExport}
          onClose={() => setIsExportOpen(false)}
        />
      )}
    </PageHero>
  );
}
