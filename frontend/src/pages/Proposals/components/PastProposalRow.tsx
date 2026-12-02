// src/pages/Proposals/components/PastProposalRow.tsx — 내 제안 목록의 지난 발표 한 줄. '결과 보기'는 리포트로 감
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Badge, Button, Menu, MenuItem } from '@/components';
import { paths } from '@/paths';
import type { ProposalSummary } from '@/types/api';
import { formatKoreanDate } from '@/utils/date';
import { DeleteProposalDialog } from './DeleteProposalDialog';
import { EditProposalDialog } from './EditProposalDialog';
import styles from './PastProposalRow.module.css';

interface PastProposalRowProps {
  proposal: ProposalSummary;
}

export function PastProposalRow({ proposal }: PastProposalRowProps) {
  const navigate = useNavigate();
  const [dialog, setDialog] = useState<'edit' | 'delete' | null>(null); // 열려 있는 창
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
        <Badge level={null} text={`발표 점수 ${proposal.latestScore}점`} />
      )}
      <Button variant="outline" onClick={() => navigate(paths.compare(proposal.id))}>
        결과 보기
      </Button>
      {/* 점 세 개 — 발표일을 잘못 넣어 여기로 왔을 때 고치거나, 끝난 제안을 지울 수 있게 (진행 중 카드와 같은 메뉴) */}
      <Menu
        label="⋯"
        triggerLabel={`${proposal.title} 메뉴`}
        triggerClassName={styles.moreButton}
        panelClassName={styles.menuUp}
      >
        <MenuItem onClick={() => setDialog('edit')}>제안 정보 수정</MenuItem>
        <MenuItem tone="danger" onClick={() => setDialog('delete')}>
          이 제안 삭제
        </MenuItem>
      </Menu>

      {dialog === 'edit' && (
        <EditProposalDialog proposalId={proposal.id} onClose={() => setDialog(null)} />
      )}
      {dialog === 'delete' && (
        <DeleteProposalDialog
          proposalId={proposal.id}
          title={proposal.title}
          onClose={() => setDialog(null)}
        />
      )}
    </article>
  );
}
