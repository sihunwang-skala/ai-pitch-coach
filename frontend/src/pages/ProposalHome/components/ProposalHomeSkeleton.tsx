// pages/ProposalHome/components/ProposalHomeSkeleton.tsx — 제안 홈을 받는 동안의 회색 자리 (도는 표시 대신)
// 단계 줄 · 최근 연습 카드 · 팁 배너 · 할 일과 달력 두 칸을 진짜 화면과 같은 자리에 회색으로
import { PageHero, SkeletonBar, SkeletonCard } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import page from '../ProposalHomePage.module.css';
import styles from './ProposalHomeSkeleton.module.css';

export function ProposalHomeSkeleton({ proposalId }: { proposalId: number }) {
  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="제안 홈"
      below={
        <div className={styles.stepper} aria-hidden="true">
          {[0, 1, 2, 3].map((key) => (
            <SkeletonBar key={key} width={132} height={32} />
          ))}
        </div>
      }
    >
      <div className={styles.body} role="status" aria-label="제안 홈을 불러오는 중이에요">
        <SkeletonCard block={160} lines={['60%']} />
        <SkeletonCard title={false} lines={['48%']} />
        <div className={page.row}>
          <SkeletonCard lines={['84%', '70%', '76%']} />
          <SkeletonCard block={140} lines={[]} />
        </div>
      </div>
    </PageHero>
  );
}
