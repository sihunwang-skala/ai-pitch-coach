// components/StepTabs/StepTabs.tsx — 헤더 안 단계 탭 (개요 → … → 질의응답 준비)
import { Link } from 'react-router';
import styles from './StepTabs.module.css';

export interface Step {
  key: string;
  label: string;
  status: 'done' | 'open' | 'locked'; // done 끝남 · open 들어갈 수 있음 · locked 이전 단계가 안 끝남
  to: string | null; // 눌렀을 때 갈 주소. 아직 화면이 없으면 null
}

interface StepTabsProps {
  current: string; // 지금 보고 있는 단계의 key
  steps: Step[];
  onLockedClick: () => void; // 잠긴 단계를 눌렀을 때 (안내 띄우기)
}

export function StepTabs({ current, steps, onLockedClick }: StepTabsProps) {
  return (
    <nav className={styles.tabs} aria-label="제안 준비 단계">
      {steps.map((step, index) => {
        const isCurrent = step.key === current;
        const stateClass = isCurrent ? styles.current : styles[step.status];
        const content = (
          <>
            <span className={styles.step}>
              {step.status === 'done' && !isCurrent ? '✓' : index + 1}
            </span>
            {step.label}
          </>
        );

        if (step.status === 'locked' || step.to === null) {
          return (
            <button
              key={step.key}
              type="button"
              className={`${styles.tab} ${stateClass}`}
              aria-disabled="true"
              onClick={onLockedClick}
            >
              {content}
            </button>
          );
        }
        return (
          <Link
            key={step.key}
            to={step.to}
            className={`${styles.tab} ${stateClass}`}
            aria-current={isCurrent ? 'step' : undefined}
          >
            {content}
          </Link>
        );
      })}
    </nav>
  );
}
