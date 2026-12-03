// pages/Report/QaReportPage.tsx — 질의응답 리포트 탭 (피그마 v5 '리포트 · 질의응답 리포트', 백엔드 #193)
// 서버 상태마다 다른 화면:
//  - READY: 리포트 (QaReportView)
//  - GRADING: 마지막 연습을 채점 중 → '리포트 만드는 중' + 회색 자리. 1.5초마다 다시 받음 (queries/qaReport)
//  - NONE: 끝난 연습이 아직 없음 → 안내 + [질의응답 연습하기]
//  - FAILED: 마지막 연습 리포트를 만들지 못함 → 회색 자리 위에 창. 닫으면 안내 카드
// 주소가 잘못된 경우는 바깥 틀(RehearsalLayout)이 없는 화면으로 처리함
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router';
import { parseQaReportTarget, type QaReportTarget } from '@/lib/qaReportTarget';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { useQaReportQuery, useSavedQaReportQuery } from '@/queries/qaReport';
import { parseId } from '@/utils/params';
import { QaReportLoading, QaReportSkeleton } from './components/QaReportLoading';
import { QaReportView } from './components/QaReportView';
import { isSamePractice } from './qaReportRules';
import styles from './components/QaReport.module.css';

export function QaReportPage() {
  const proposalId = parseId(useParams().proposalId);
  const { search } = useLocation();
  const target = parseQaReportTarget(search);
  if (proposalId === null || target === null) return <NotFoundPage />;
  if (target !== undefined) return <QaReport proposalId={proposalId} target={target} />;
  const pickedId = parseId(new URLSearchParams(search).get('report') ?? undefined);
  if (pickedId !== null) return <SavedQaReport proposalId={proposalId} reportId={pickedId} />;
  return <QaReport proposalId={proposalId} />;
}

// 고른 지난 연습: 저장해 둔 리포트를 그대로. 다음 연습 질문 고르기는 마지막 연습에서만 (서버가 지금 발표에만 넣음)
function SavedQaReport({ proposalId, reportId }: { proposalId: number; reportId: number }) {
  const navigate = useNavigate();
  const { data, isError } = useSavedQaReportQuery(proposalId, reportId);
  if (isError) {
    return (
      <Empty
        title="그 연습의 리포트를 찾을 수 없어요"
        text="마지막 연습 리포트를 볼 수 있어요."
        action={{ label: '마지막 연습 보기', onClick: () => navigate(paths.qaReport(proposalId)) }}
      />
    );
  }
  if (data?.report == null) return <QaReportPending />; // 도는 표시 대신 회색 자리
  return (
    <QaReportView key={`saved-${reportId}`} proposalId={proposalId} report={data.report} readOnly />
  );
}

function QaReport({ proposalId, target }: { proposalId: number; target?: QaReportTarget }) {
  const { data, isError, refetch } = useQaReportQuery(proposalId, { target });
  // 종료 직후 연 리포트(talkId·practice)도 지금 마지막 연습이면 다음 회차 질문을 고를 수 있게 — 마지막 연습 리포트와 비교
  // (예전에는 이 주소면 늘 읽기 전용이라, 연습을 끝내고 바로 온 리포트에서 + · 체크 · [다음 회차에 넣기]가 모두 꺼져 있었음)
  const { data: latest } = useQaReportQuery(proposalId, { enabled: target !== undefined });

  // 받아 둔 리포트가 있으면 다시 받기가 실패해도 그대로 보여 줌 (React Query는 실패해도 data를 둠 — 인서 님 #199 1).
  // 채점 중 1.5초마다 받다 한 번 실패해도 채점 중 화면 그대로, 다음 받기에서 이어짐
  if (isError && data === undefined) {
    return (
      <Empty
        title="질의응답 리포트를 불러오지 못했어요"
        text="잠시 뒤 다시 시도해 주세요."
        action={{ label: '다시 불러오기', onClick: () => void refetch() }}
      />
    );
  }
  if (data === undefined) return <QaReportPending />;
  if (data.status === 'READY' && data.report !== null) {
    // 연습이 바뀌면(다른 탭에서 연습을 끝내고 다시 받음) 지난 연습에서 고른 질문을 버림 (key)
    return (
      <QaReportView
        key={`${target?.talkId ?? ''}-${data.report.practice}`}
        proposalId={proposalId}
        report={data.report}
        readOnly={
          target !== undefined &&
          !(latest?.status === 'READY' && isSamePractice(data.report, latest.report))
        }
      />
    );
  }
  if (data.status === 'GRADING') return <QaReportLoading proposalId={proposalId} />;
  if (data.status === 'FAILED') return <Failed proposalId={proposalId} />;
  return target ? <NotFoundPage /> : <None proposalId={proposalId} />;
}

// 끝난 연습이 아직 없음 (피그마 '질의응답 리포트 · 끝난 연습 없음 (NONE)')
function None({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  return (
    <Empty
      title="아직 끝난 질의응답 연습이 없어요"
      text="연습을 끝내면 리포트가 여기에 만들어져요."
      action={{ label: '질의응답 연습하기', onClick: () => navigate(paths.qa(proposalId)) }}
    />
  );
}

// 마지막 연습 리포트를 만들지 못함 (피그마 '만들지 못함 (FAILED) · 모달'). 창을 닫으면 같은 안내를 카드로
function Failed({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [isClosed, setIsClosed] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog !== null && !dialog.open) dialog.showModal();
  }, []);

  const practiceAgain = () => navigate(paths.qa(proposalId));

  if (isClosed) {
    return (
      <Empty
        title="리포트를 만들지 못했어요"
        text="질의응답 연습을 다시 하면 새 리포트가 만들어져요."
        action={{ label: '질의응답 다시 연습하기', onClick: practiceAgain }}
      />
    );
  }
  return (
    <>
      <QaReportSkeleton />
      <dialog
        ref={dialogRef}
        className={styles.dialog}
        aria-labelledby="qa-failed-title"
        onClose={() => setIsClosed(true)}
      >
        <h2 id="qa-failed-title" className={styles.dialogTitle}>
          리포트를 만들지 못했어요
        </h2>
        <p className={styles.dialogText}>질의응답 연습을 다시 하면 새 리포트가 만들어져요.</p>
        <div className={styles.dialogActions}>
          <button
            type="button"
            className={shared.outline}
            onClick={() => dialogRef.current?.close()}
          >
            닫기
          </button>
          <button type="button" className={shared.primary} onClick={practiceAgain}>
            질의응답 다시 연습하기
          </button>
        </div>
      </dialog>
    </>
  );
}

// 가운데 동그라미 아이콘 + 제목 + 한 줄 + 버튼 (피그마 section.card.empty)
function Empty({
  title,
  text,
  action,
}: {
  title: string;
  text: string;
  action: { label: string; onClick: () => void };
}) {
  return (
    <section className={styles.empty}>
      <span className={styles.emptyIcon} aria-hidden="true">
        {/* 말풍선 (질의응답) */}
        <svg
          width="28"
          height="28"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l.9-4.4A8 8 0 1 1 21 12z" />
        </svg>
      </span>
      <h2 className={styles.emptyTitle}>{title}</h2>
      <p className={styles.emptyText}>{text}</p>
      <button type="button" className={shared.primary} onClick={action.onClick}>
        {action.label}
      </button>
    </section>
  );
}

// 받는 동안: 회색 자리는 aria-hidden이라, 바깥에 이름 있는 상태 요소를 둬서 화면 읽기 프로그램에 알림
// (발표 리포트 ReportPage와 같은 방식, #349 지원 님)
function QaReportPending() {
  return (
    <div role="status" aria-label="질의응답 리포트를 불러오는 중이에요">
      <QaReportSkeleton />
    </div>
  );
}
