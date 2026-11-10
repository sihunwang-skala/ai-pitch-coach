// pages/Overview/components/NextStepList.tsx — 다음에 할 일 목록 (지금 할 일 하나만 강조)
import styles from './NextStepList.module.css';

const STEPS = [
  '문서 3종 올리기',
  'RFP 요구사항 확인',
  '제안 전략 확정',
  '보완 항목 고치기',
  '리허설 영상 올리기',
  '꼬리질문 연습',
];

interface NextStepListProps {
  currentIndex: number; // 지금 할 일의 순서 (0부터)
}

export function NextStepList({ currentIndex }: NextStepListProps) {
  return (
    <ol className={styles.list}>
      {STEPS.map((step, index) => {
        const isCurrent = index === currentIndex;

        return (
          <li key={step} className={`${styles.item} ${isCurrent ? styles.current : ''}`}>
            <span className={styles.mark} aria-hidden="true">
              {isCurrent ? '◉' : '○'}
            </span>
            {step}
          </li>
        );
      })}
    </ol>
  );
}
