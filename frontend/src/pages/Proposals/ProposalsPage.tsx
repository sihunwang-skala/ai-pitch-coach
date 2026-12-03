// src/pages/Proposals/ProposalsPage.tsx — 내 제안 목록 (메인 화면, 피그마 v4)
import { useState } from 'react';
import { PageHero } from '@/components';
import { useProposalsQuery } from '@/queries/proposals';
import type { ProposalSummary } from '@/types/api';
import { countDaysUntil } from '@/utils/date';
import { NewProposalDialog } from './components/NewProposalDialog';
import { PastProposalRow } from './components/PastProposalRow';
import { ProposalCard } from './components/ProposalCard';
import { ProposalsSkeleton } from './components/ProposalsSkeleton';
import styles from './ProposalsPage.module.css';

type Filter = 'all' | 'inProgress' | 'past';

// 발표일이 가까운 순서. 발표일이 없는 제안은 맨 뒤
function sortByPresentationDate(proposals: ProposalSummary[]): ProposalSummary[] {
  return [...proposals].sort((a, b) => {
    if (a.presentationDate === null) return 1;
    if (b.presentationDate === null) return -1;
    return a.presentationDate.localeCompare(b.presentationDate);
  });
}

export function ProposalsPage() {
  const { data, isPending, isError, error } = useProposalsQuery();
  const [filter, setFilter] = useState<Filter>('all');
  const [keyword, setKeyword] = useState('');
  const [isCreating, setIsCreating] = useState(false); // 새 제안 만들기 창이 열려 있는지

  if (isPending) return <ProposalsSkeleton />; // 도는 표시 대신 회색 자리
  if (isError) return <p>{error.message}</p>;

  const inProgress = sortByPresentationDate(data.filter((item) => item.status === 'IN_PROGRESS'));
  const past = data.filter((item) => item.status === 'COMPLETED');
  const matches = (item: ProposalSummary) => item.title.includes(keyword.trim());

  const tabs: { value: Filter; label: string }[] = [
    { value: 'all', label: `전체 ${data.length}` },
    { value: 'inProgress', label: `진행 중 ${inProgress.length}` },
    { value: 'past', label: `지난 발표 ${past.length}` },
  ];
  const shownInProgress = filter === 'past' ? [] : inProgress.filter(matches);
  const shownPast = filter === 'inProgress' ? [] : past.filter(matches);
  // D-day를 진한 색으로 강조할 제안: 발표일이 오늘이거나 아직 안 지난 것 중 가장 가까운 하나 (피그마 v3 '화면 설명' 2번)
  const nearestId = findNearestId(inProgress);

  return (
    <PageHero
      title="내 제안"
      subtitle={`발표일이 가까운 순서로 보여 드려요. 진행 중 ${inProgress.length}개 · 지난 발표 ${past.length}개`}
      actions={
        <>
          <input
            className={styles.search}
            type="search"
            placeholder="제안 이름으로 찾기"
            aria-label="제안 이름으로 찾기"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
          <button className={styles.create} type="button" onClick={() => setIsCreating(true)}>
            + 새 제안
          </button>
        </>
      }
    >
      <div className={styles.tabs} role="tablist" aria-label="제안 걸러 보기">
        {tabs.map((tab) => (
          <button
            key={tab.value}
            type="button"
            role="tab"
            aria-selected={filter === tab.value}
            className={`${styles.tab} ${filter === tab.value ? styles.tabSelected : ''}`}
            onClick={() => setFilter(tab.value)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {filter !== 'past' && (
        <ul className={styles.grid}>
          {shownInProgress.map((proposal) => (
            <li key={proposal.id}>
              <ProposalCard proposal={proposal} isNearest={proposal.id === nearestId} />
            </li>
          ))}
          <li>
            <button type="button" className={styles.newCard} onClick={() => setIsCreating(true)}>
              <span className={styles.plus} aria-hidden="true">
                +
              </span>
              <span className={styles.newTitle}>새 제안 만들기</span>
              <span className={styles.newText}>발표일을 넣으면 D-day를 계산해 드려요</span>
            </button>
          </li>
        </ul>
      )}

      {shownPast.length > 0 && (
        <section className={styles.past}>
          <h2 className={styles.pastTitle}>지난 발표</h2>
          <ul className={styles.pastList}>
            {shownPast.map((proposal) => (
              <li key={proposal.id}>
                <PastProposalRow proposal={proposal} />
              </li>
            ))}
          </ul>
        </section>
      )}

      {isCreating && <NewProposalDialog onClose={() => setIsCreating(false)} />}
    </PageHero>
  );
}

// 발표일까지 남은 날이 0 이상인 제안 중 가장 가까운 것의 id. 없으면 null
function findNearestId(proposals: ProposalSummary[]): number | null {
  let nearest: { id: number; days: number } | null = null;
  for (const proposal of proposals) {
    if (proposal.presentationDate === null) continue;
    const days = countDaysUntil(proposal.presentationDate);
    if (days >= 0 && (nearest === null || days < nearest.days)) nearest = { id: proposal.id, days };
  }
  return nearest?.id ?? null;
}
