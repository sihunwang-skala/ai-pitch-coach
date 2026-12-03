// pages/Rehearsal/components/RehearsalSkeleton.tsx — 발표 리허설(장치 확인 · 실시간 발표 · 영상 올리기)에 들어가기 전
// 필수 자료를 확인하는 동안의 회색 자리 (도는 표시 대신). 큰 영상 칸과 오른쪽 확인 카드 자리를 회색으로
import { PageHero, SkeletonCard } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import styles from './RehearsalSkeleton.module.css';

export function RehearsalSkeleton({ proposalId }: { proposalId: number }) {
  return (
    <PageHero eyebrow={<ProposalSwitch proposalId={proposalId} />} title="발표 리허설">
      <div className={styles.row} role="status" aria-label="발표 리허설을 준비하는 중이에요">
        <SkeletonCard block={360} lines={['36%']} />
        <SkeletonCard lines={['78%', '62%', '84%', '70%', '56%']} />
      </div>
    </PageHero>
  );
}
