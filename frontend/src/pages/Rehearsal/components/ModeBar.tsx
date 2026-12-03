// pages/Rehearsal/components/ModeBar.tsx — 실시간 발표 ↔ 영상 올리기를 고르는 줄 + 오른쪽 회차 표시 (피그마 v4 modebar)
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import styles from './ModeBar.module.css';

interface ModeBarProps {
  proposalId: number;
  mode: 'live' | 'upload'; // 지금 보고 있는 쪽
  attemptLabel: string; // '회차' 또는 '다음 회차'
  attemptNo: number | null; // 아직 모르면 null
}

export function ModeBar({ proposalId, mode, attemptLabel, attemptNo }: ModeBarProps) {
  const navigate = useNavigate();

  // 지금 보고 있는 쪽을 다시 누르면 아무것도 하지 않음
  // (실시간 발표 중에 '실시간 발표'를 누르면 장치 확인으로 돌아가 녹화가 사라졌음)
  function go(target: ModeBarProps['mode']) {
    if (target === mode) return;
    navigate(target === 'live' ? paths.rehearsal(proposalId) : paths.rehearsalUpload(proposalId));
  }

  return (
    <div className={styles.bar}>
      <div className={styles.tabs} role="tablist" aria-label="리허설 방식">
        {/* 실시간 발표는 장치 확인부터 거침 */}
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'live'}
          className={`${styles.tab} ${styles.live}`}
          onClick={() => go('live')}
        >
          실시간 발표
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'upload'}
          className={styles.tab}
          onClick={() => go('upload')}
        >
          영상 올리기
        </button>
      </div>

      <span className={styles.meta}>
        {attemptLabel} <strong>{attemptNo === null ? '–' : `${attemptNo}회차`}</strong>
      </span>
    </div>
  );
}
