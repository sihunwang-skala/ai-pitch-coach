// pages/Compare/components/CompareSkeleton.tsx — 회차 비교를 받는 동안의 회색 자리 (도는 표시 대신)
// 리포트 머리(RehearsalLayout) 아래에 점수 꺾은선 카드 · 지표 표 카드 · 코칭 카드 자리를 회색으로
import { SkeletonCard } from '@/components';
import styles from './CompareSkeleton.module.css';

export function CompareSkeleton() {
  return (
    <div className={styles.page} role="status" aria-label="회차 비교를 불러오는 중이에요">
      <div className={styles.row}>
        <SkeletonCard block={220} lines={['40%']} chips={2} />
        <SkeletonCard lines={['80%', '66%', '74%', '58%']} />
      </div>
      <SkeletonCard lines={['92%', '86%', '90%', '70%', '84%']} chips={3} />
    </div>
  );
}
