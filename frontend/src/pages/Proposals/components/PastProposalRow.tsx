// src/pages/Proposals/components/PastProposalRow.tsx — 내 제안 목록의 지난 발표 한 줄. '결과 보기'는 리포트로 감
import { useNavigate } from 'react-router';
import { Badge, Button } from '@/components';
import { paths } from '@/paths';
import type { ProposalSummary } from '@/types/api';
import { formatKoreanDate } from '@/utils/date';
import styles from './PastProposalRow.module.css';

interface PastProposalRowProps {
  proposal: ProposalSummary;
}

export function PastProposalRow({ proposal }: PastProposalRowProps) {
  const navigate = useNavigate();
  const dateText =
    proposal.presentationDate === null
      ? null
      : `발표일 ${formatKoreanDate(proposal.presentationDate)}`;
  const clientText = proposal.clientName === null ? null : `발주처 ${proposal.clientName}`;
  const metaText = [clientText, dateText].filter((text) => text !== null).join(' · ');

  return (
    <article className={styles.row}>
      <Badge level={null} text="발표 끝남" />
      <div className={styles.body}>
        <h3 className={styles.title}>{proposal.title}</h3>
        <p className={styles.meta}>{metaText}</p>
      </div>
      {proposal.latestScore !== null && (
        <Badge level={null} text={`발표 점수 ${proposal.latestScore} / 5`} />
      )}
      <Button variant="outline" onClick={() => navigate(paths.compare(proposal.id))}>
        결과 보기
      </Button>
    </article>
  );
}
