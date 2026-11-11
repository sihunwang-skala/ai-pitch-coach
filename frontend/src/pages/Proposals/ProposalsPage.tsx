// src/pages/Proposals/ProposalsPage.tsx - 내 제안 목록 (메인 화면)
import { Loading } from '@/components';
import { useProposalsQuery } from '@/queries/proposals';
import { ProposalCard } from './components/ProposalCard';
import styles from './ProposalsPage.module.css';

export function ProposalsPage() {
  // 4단계 훅 호출 -> 상태 3가지 중 하나: 받는 중 / 실패 / 성공(data)
  const { data, isPending, isError, error } = useProposalsQuery();

  if (isPending) return <Loading />;
  if (isError) return <p>{error.message}</p>;

  return (
    <div className={styles.page}>
      <h1>내 제안</h1>
      <div className={styles.grid}>
        {data.map((proposal) => (
          <ProposalCard key={proposal.id} proposal={proposal} />
        ))}
      </div>
    </div>
  );
}
