// pages/Qa/components/QaMicDialog.tsx — 연습 화면에 들어오면 뜨는 마이크 확인 창 (피그마 '질의응답 연습 — 들어왔을 때 (마이크 확인 모달)')
// 마이크를 쓸 수 있으면 이름과 '연결됨', 권한이 막혔으면 '차단됨'과 다시 확인 버튼을 보여 줌
// 피그마의 '마이크 소리 크기' 막대는 아직 없음 — 확인이 끝나면 마이크를 바로 꺼서(useMicCheck) 소리 크기를 잴 수 없음
import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import type { MicStatus } from '../useMicCheck';
import styles from './QaMicDialog.module.css';

interface QaMicDialogProps {
  proposalId: number;
  status: MicStatus;
  label: string | null; // 마이크 이름 (모르면 null)
  onRetry: () => void; // '다시 확인'을 눌렀을 때
  onClose: () => void; // 창을 닫았을 때 (확인 · X · Esc)
}

// 상태마다 창에 적을 글
const TEXT: Record<MicStatus, { title: string; description: string; chip: string }> = {
  checking: {
    title: '마이크를 확인하고 있어요',
    description: '질의응답은 목소리로 답해요. 브라우저가 마이크 사용을 물으면 허용해 주세요.',
    chip: '확인 중',
  },
  ready: {
    title: '마이크를 확인해 주세요',
    description: '질의응답은 목소리로 답해요. 브라우저가 마이크 사용을 물으면 허용해 주세요.',
    chip: '연결됨',
  },
  blocked: {
    title: '마이크를 쓸 수 없어요',
    description:
      '브라우저에서 마이크 사용이 막혀 있어요. 브라우저 설정에서 마이크를 허용해 주세요.',
    chip: '차단됨',
  },
};

// 마이크 줄의 작은 글
function getMicText(status: MicStatus, label: string | null): string {
  if (status === 'checking') return '권한을 기다리고 있어요';
  if (status === 'blocked') return '사용이 막혀 있어요';
  // 권한만 확인하고 소리는 재지 않음(useMicCheck) — 들리는지가 아니라 쓸 수 있는지만 말함 (#202 리뷰)
  return label === null ? '마이크를 쓸 수 있어요' : `${label} · 마이크를 쓸 수 있어요`;
}

export function QaMicDialog({ proposalId, status, label, onRetry, onClose }: QaMicDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const text = TEXT[status];

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  // 칩 색: 연결됨은 초록, 차단됨은 빨강, 확인 중은 색 없음
  const chipTone = status === 'ready' ? shared.good : status === 'blocked' ? shared.bad : '';

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="qa-mic-title"
      onClose={onClose}
    >
      <button type="button" className={styles.close} aria-label="닫기" onClick={onClose}>
        {/* X (16px) */}
        <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
          <path
            d="M3 3l10 10M13 3 3 13"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </svg>
      </button>
      <h2 id="qa-mic-title" className={styles.title}>
        {text.title}
      </h2>
      <p className={styles.text}>{text.description}</p>

      {/* 마이크 줄 — 왼쪽: 이름과 상태 글 / 오른쪽: 상태 칩. 바뀌면 읽어 줌 */}
      <div className={styles.row} role="status">
        <div className={styles.rowText}>
          <strong className={styles.rowTitle}>마이크</strong>
          <span className={styles.rowSub}>{getMicText(status, label)}</span>
        </div>
        <span className={`${shared.chip} ${chipTone}`}>{text.chip}</span>
      </div>

      <div className={styles.actions}>
        {status === 'blocked' ? (
          <>
            <button
              type="button"
              className={shared.outline}
              onClick={() => navigate(paths.home(proposalId))}
            >
              제안 홈으로
            </button>
            <button type="button" className={shared.primary} onClick={onRetry}>
              다시 확인
            </button>
          </>
        ) : (
          // 확인하는 중에는 아직 누를 수 없음
          <button
            type="button"
            className={shared.primary}
            disabled={status !== 'ready'}
            onClick={onClose}
          >
            확인
          </button>
        )}
      </div>
    </dialog>
  );
}
