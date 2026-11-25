// layouts/HeaderNotifications.tsx — 헤더의 알림 버튼 (종 아이콘). 누르면 아래로 작은 창이 열려 알림 목록이 보임
// 지금 알림은 한 가지: 분석 중 창을 닫은 회차가 끝났거나 실패했을 때. 새 알림이 있으면 종에 빨간 숫자가 붙음
import { useSyncExternalStore } from 'react';
import { useQueries } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { Menu } from '@/components';
import {
  getWatchedAnalyses,
  dismissWatching,
  stopWatching,
  subscribeWatchedAnalyses,
  type WatchedAnalysis,
} from '@/lib/analysisWatch';
import { paths } from '@/paths';
import {
  attemptStatusOptions,
  isAttemptGone,
  useCancelWatchedAttemptMutation,
} from '@/queries/attempts';
import type { AttemptStatusResponse } from '@/types/api';
import styles from './HeaderNotifications.module.css';

interface Notice {
  text: string;
  actionLabel: string;
  to: string; // 버튼을 누르면 갈 주소
  isFailed: boolean; // true면 가기 전에 실패한 회차를 지움 (분석 중 창의 다시 하기와 같게)
}

// 지금 상태에서 보여 줄 안내. 아직 분석 중이면 null
function toNotice(item: WatchedAnalysis, attempt: AttemptStatusResponse): Notice | null {
  if (attempt.status === 'DONE') {
    return {
      text: `${attempt.attemptNo}회차 분석이 끝났어요.`,
      actionLabel: '리포트 보기',
      to: paths.report(item.proposalId, attempt.attemptId),
      isFailed: false,
    };
  }

  if (attempt.status === 'FAILED') {
    // 실시간으로 녹화한 회차면 장치 확인부터, 파일로 올린 회차면 올리기 화면으로
    const isLive = item.source === 'RECORDING';
    return {
      text: `${attempt.attemptNo}회차 분석에 실패했어요.`,
      actionLabel: isLive ? '다시 발표하기' : '다시 올리기',
      to: isLive ? paths.rehearsal(item.proposalId) : paths.rehearsalUpload(item.proposalId),
      isFailed: true,
    };
  }
  return null;
}

export function HeaderNotifications() {
  const navigate = useNavigate();
  const cancel = useCancelWatchedAttemptMutation();
  const watched = useSyncExternalStore(subscribeWatchedAnalyses, getWatchedAnalyses);
  // 지켜보는 회차마다 상태를 물음 (분석 중 창과 같은 설정 — 끝날 때까지 5초마다)
  const results = useQueries({
    queries: watched.map((item) => attemptStatusOptions(item.proposalId, item.attemptId)),
  });

  // 목록 한 줄 = 지켜보는 회차 하나. notice가 null이면 아직 분석 중
  const rows = watched.map((item, index) => {
    const attempt = results[index]?.data;
    return {
      ...item,
      attemptNo: attempt?.attemptNo ?? null, // 상태를 아직 못 받았으면 null
      isGone: isAttemptGone(results[index]?.error), // 회차가 없어짐(404, 예: 그 사이 제안을 지움) → 더 묻지 않음. 잠깐 끊긴 건 분석 중으로 둠
      notice: attempt === undefined ? null : toNotice(item, attempt),
    };
  });

  // 알림의 버튼: 실패한 회차면 지운 뒤에 감 — 안 지우면 실패 회차가 목록에 쌓임
  // onSettled: 지우기가 실패해도 다시 할 수는 있어야 함
  function handleAction(row: WatchedAnalysis, notice: Notice) {
    stopWatching(row.attemptId);
    if (!notice.isFailed) {
      navigate(notice.to);
      return;
    }
    cancel.mutate(
      { proposalId: row.proposalId, attemptId: row.attemptId },
      { onSettled: () => navigate(notice.to) },
    );
  }

  // 새 알림 개수 = 끝났거나 실패한 회차 수 (아직 분석 중인 줄은 세지 않음)
  const newCount = rows.filter((row) => row.notice !== null).length;

  return (
    <Menu
      triggerClassName={styles.bell}
      size="wide"
      label={
        <>
          <svg viewBox="0 0 18 18" width="18" height="18" aria-hidden="true">
            <path
              d="M9 2.5a4.5 4.5 0 0 0-4.5 4.5v2.6L3 12.5h12l-1.5-2.9V7A4.5 4.5 0 0 0 9 2.5Zm-1.6 12a1.7 1.7 0 0 0 3.2 0"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          {newCount > 0 && (
            <span className={styles.count} aria-hidden="true">
              {newCount}
            </span>
          )}
          {/* 화면에는 안 보이고, 화면을 읽어 주는 프로그램이 읽는 이름 */}
          <span className={styles.srOnly}>
            {newCount > 0 ? `알림, 새 알림 ${newCount}개` : '알림'}
          </span>
        </>
      }
    >
      <p className={styles.title}>알림</p>
      {rows.length === 0 && <p className={styles.empty}>새 알림이 없어요.</p>}
      <ul className={styles.list}>
        {rows.map((row) => (
          <li key={row.attemptId} className={styles.row}>
            {row.notice === null ? (
              // 아직 분석 중 — 끝나면 이 줄이 알림으로 바뀜. 상태를 못 받으면 지우기만 할 수 있음
              <p className={styles.waiting}>
                {row.isGone
                  ? `${row.attemptNo === null ? '' : `${row.attemptNo}회차 `}분석 상태를 확인할 수 없어요.`
                  : row.attemptNo === null
                    ? '분석 상태를 확인하고 있어요.'
                    : `${row.attemptNo}회차를 분석하고 있어요.`}
              </p>
            ) : (
              <>
                <p className={styles.text}>{row.notice.text}</p>
                {/* role="menuitem"이라서 누르면 알림 창이 닫힘 (Menu의 규칙) */}
                <button
                  type="button"
                  role="menuitem"
                  className={styles.action}
                  onClick={() => {
                    if (row.notice !== null) handleAction(row, row.notice);
                  }}
                >
                  {row.notice.actionLabel}
                </button>
              </>
            )}
            <button
              type="button"
              className={styles.remove}
              aria-label="알림 지우기"
              onClick={() => dismissWatching(row.attemptId)}
            >
              ×
            </button>
          </li>
        ))}
      </ul>
    </Menu>
  );
}
