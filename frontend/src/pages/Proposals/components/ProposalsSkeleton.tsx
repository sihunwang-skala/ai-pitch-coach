// pages/Proposals/components/ProposalsSkeleton.tsx — 내 제안 목록을 받는 동안의 회색 자리 (도는 표시 대신)
// 제목은 그대로 두고, 걸러 보기 탭 자리와 제안 카드 자리를 같은 배치로 회색 막대로 그림
import { PageHero, SkeletonBar, SkeletonCard } from '@/components';
import page from '../ProposalsPage.module.css';
import styles from './ProposalsSkeleton.module.css';

const CARD_COUNT = 6;

export function ProposalsSkeleton() {
  return (
    <PageHero title="내 제안">
      <div role="status" aria-label="내 제안을 불러오는 중이에요">
        <div className={styles.tabs} aria-hidden="true">
          <SkeletonBar width={64} height={28} />
          <SkeletonBar width={80} height={28} />
          <SkeletonBar width={88} height={28} />
        </div>
        <ul className={page.grid} aria-hidden="true">
          {Array.from({ length: CARD_COUNT }, (_, key) => (
            <li key={key}>
              <SkeletonCard lines={['72%', '48%', '90%']} chips={1} />
            </li>
          ))}
        </ul>
      </div>
    </PageHero>
  );
}
