// pages/Rehearsal/components/RoundAction.tsx — 실시간 발표 아래 동그란 그림 버튼 (질의응답 연습 화면의 버튼과 같은 모양)
// 동그라미 안에 그림, 아래에 작은 이름. 이름이 버튼의 이름이 됨
import type { MouseEvent } from 'react';
import styles from './RoundAction.module.css';

export type RoundIcon = 'pause' | 'play' | 'stop' | 'retake' | 'upload';

interface RoundActionProps {
  icon: RoundIcon;
  label: string;
  tone?: 'accent' | 'soft'; // accent: 채운 청록 / soft: 옅은 바탕 (다시 찍기처럼 덜 앞세울 버튼)
  size?: 'large' | 'small';
  disabled?: boolean;
  onClick: () => void;
}

export function RoundAction({
  icon,
  label,
  tone = 'accent',
  size = 'large',
  disabled = false,
  onClick,
}: RoundActionProps) {
  function handleClick(event: MouseEvent<HTMLButtonElement>) {
    // 마우스로 누른 뒤 포커스가 버튼에 남으면 발표용 리모컨의 스페이스·엔터가 이 버튼을 또 누름 → 포커스를 놓음
    // (키보드로 누른 클릭은 detail이 0 — 키보드로 다니는 사람의 자리는 그대로 둠)
    if (event.detail > 0) event.currentTarget.blur();
    onClick();
  }

  return (
    <button
      type="button"
      className={`${styles.round} ${styles[tone]} ${styles[size]}`}
      disabled={disabled}
      onClick={handleClick}
    >
      <span className={styles.circle}>
        <Icon name={icon} />
      </span>
      {label}
    </button>
  );
}

function Icon({ name }: { name: RoundIcon }) {
  switch (name) {
    case 'pause': // 세로 막대 두 개
      return (
        <svg viewBox="0 0 24 24" className={styles.icon} aria-hidden="true">
          <rect x="6" y="5" width="4" height="14" rx="1.5" fill="currentColor" />
          <rect x="14" y="5" width="4" height="14" rx="1.5" fill="currentColor" />
        </svg>
      );
    case 'play': // 재생 세모 (질의응답 연습 시작하기와 같음)
      return (
        <svg viewBox="0 0 24 24" className={styles.icon} aria-hidden="true">
          <path
            d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"
            fill="currentColor"
          />
        </svg>
      );
    case 'stop': // 정지 네모 (질의응답 답변 끝내기와 같음)
      return (
        <svg viewBox="0 0 24 24" className={styles.icon} aria-hidden="true">
          <rect x="5" y="5" width="14" height="14" rx="3" fill="currentColor" />
        </svg>
      );
    case 'retake': // 되돌아 도는 화살표
      return (
        <svg viewBox="0 0 24 24" className={styles.icon} aria-hidden="true">
          <path
            d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      );
    case 'upload': // 위로 올리는 화살표
      return (
        <svg viewBox="0 0 24 24" className={styles.icon} aria-hidden="true">
          <path
            d="M12 16V4M7 9l5-5 5 5M5 20h14"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      );
  }
}
