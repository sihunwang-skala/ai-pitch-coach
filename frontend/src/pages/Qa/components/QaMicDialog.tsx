// pages/Qa/components/QaMicDialog.tsx — 연습 화면에 들어오면 뜨는 마이크 확인 창 (피그마 '질의응답 연습 — 들어왔을 때 (마이크 확인 모달)')
// 마이크를 쓸 수 있으면 마이크 고르기(여러 개일 때)·소리 크기 막대·'연결됨', 권한이 막혔으면 '차단됨'과 다시 확인 버튼을 보여 줌
// 스피커 확인을 누르면 기본 출력 장치로 짧은 소리를 틂 (12/2 시훈 님 요청 — 줌처럼 시작 전에 마이크·스피커 확인)
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { playTestTone } from '@/lib/audio/testTone';
import type { MicCheck, MicStatus } from '../useMicCheck';
import styles from './QaMicDialog.module.css';

interface QaMicDialogProps {
  proposalId: number;
  mic: MicCheck; // 마이크 상태·목록·소리 크기 (useMicCheck)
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

// 마이크 줄의 작은 글. 고르기 칸이 있으면 이름은 칸에 보이므로 빼고 적음
// 소리가 실제로 잡히기 전에는 쓸 수 있는지만, 잡힌 뒤에는 들린다고 말함
function getMicText(mic: MicCheck, hasSelect: boolean): string {
  if (mic.status === 'checking') return '권한을 기다리고 있어요';
  if (mic.status === 'blocked') return '사용이 막혀 있어요';
  const state = mic.heard ? '소리가 잘 들려요' : '마이크를 쓸 수 있어요';
  return hasSelect || mic.label === null ? state : `${mic.label} · ${state}`;
}

export function QaMicDialog({ proposalId, mic, onClose }: QaMicDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const { status } = mic;
  const text = TEXT[status];
  const hasSelect = status === 'ready' && mic.devices.length > 1;
  const [isPlaying, setIsPlaying] = useState(false); // 스피커 확인 소리를 트는 중

  // 스피커 확인: 누른 안에서 AudioContext를 만들어야 소리가 남 (브라우저 자동 재생 막기)
  async function handleSpeakerTest() {
    setIsPlaying(true);
    let context: AudioContext | null = null;
    try {
      context = new AudioContext();
      await context.resume();
      await playTestTone(context);
    } catch {
      // 소리를 못 내도 연습은 할 수 있음 — 들리지 않으면 사용자가 스피커를 확인함
    } finally {
      void context?.close().catch(() => undefined);
      setIsPlaying(false);
    }
  }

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
      <div className={`${styles.row} ${status === 'ready' ? styles.joined : ''}`} role="status">
        <div className={styles.rowText}>
          <strong className={styles.rowTitle}>마이크</strong>
          <span className={styles.rowSub}>{getMicText(mic, hasSelect)}</span>
        </div>
        <span className={`${shared.chip} ${chipTone}`}>{text.chip}</span>
      </div>

      {/* 마이크를 쓸 수 있을 때: 고르기 칸(여러 개일 때) + 말하면 움직이는 소리 크기 막대 */}
      {status === 'ready' && (
        <div className={styles.micControls}>
          {hasSelect && (
            <label className={styles.selectWrap}>
              <span className={styles.srOnly}>마이크 고르기</span>
              <select
                className={styles.select}
                value={mic.currentId}
                onChange={(event) => mic.choose(event.target.value)}
              >
                {mic.devices.map((device) => (
                  <option key={device.deviceId} value={device.deviceId}>
                    {device.label}
                  </option>
                ))}
              </select>
              {/* 아래 화살표 */}
              <svg
                className={styles.selectIcon}
                viewBox="0 0 16 16"
                width="16"
                height="16"
                aria-hidden="true"
              >
                <path
                  d="M4 6l4 4 4-4"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </label>
          )}
          <div className={styles.level}>
            <span className={styles.levelText}>마이크 소리 크기</span>
            <span className={styles.meter} aria-hidden="true">
              <span className={styles.meterFill} style={{ width: `${mic.level * 100}%` }} />
            </span>
          </div>
        </div>
      )}

      {/* 스피커 줄 — 누르면 기본 출력 장치로 짧은 소리를 틂 */}
      <div className={styles.row}>
        <div className={styles.rowText}>
          <strong className={styles.rowTitle}>스피커</strong>
          <span className={styles.rowSub}>기본 출력 장치</span>
        </div>
        <button
          type="button"
          className={`${shared.outline} ${styles.small}`}
          disabled={isPlaying}
          onClick={() => void handleSpeakerTest()}
        >
          {isPlaying ? '재생 중' : '스피커 확인'}
        </button>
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
            {/* 고른 마이크가 안 열려서 막혔을 수 있음 → 기본 마이크로 바꿔 다시 확인 */}
            {mic.chosenId !== '' && (
              <button type="button" className={shared.outline} onClick={mic.retryWithDefault}>
                기본 마이크로 다시 확인
              </button>
            )}
            <button type="button" className={shared.primary} onClick={mic.retry}>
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
