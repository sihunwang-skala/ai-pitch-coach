// layouts/ProposalSwitch.tsx — 제목 위 제안 이름 칩. 누르면 다른 제안으로 넘어가는 목록이 열림 (피그마 v4 '제안 바꾸기')
import { useState } from 'react';
import { Menu, MenuItem } from '@/components';
import { EditProposalDialog } from '@/pages/Proposals/components/EditProposalDialog';
import { NewProposalDialog } from '@/pages/Proposals/components/NewProposalDialog';
import { paths } from '@/paths';
import { useProposalsQuery } from '@/queries/proposals';
import type { ProposalSummary } from '@/types/api';
import { countDaysUntil, formatDday, formatMonthDay } from '@/utils/date';
import styles from './ProposalSwitch.module.css';

interface ProposalSwitchProps {
  proposalId: number; // 지금 보고 있는 제안
}

// 진행 중인 제안을 발표일이 가까운 순서로, 지난 발표는 그 뒤에
function sortForSwitch(proposals: ProposalSummary[]): ProposalSummary[] {
  return [...proposals].sort((a, b) => {
    if (a.status !== b.status) return a.status === 'IN_PROGRESS' ? -1 : 1;
    if (a.presentationDate === null) return 1;
    if (b.presentationDate === null) return -1;
    return a.presentationDate.localeCompare(b.presentationDate);
  });
}

// 이름 아래 작은 줄 — '발표 11월 28일 · D-12' / '발표 10월 30일 · 지난 발표'
function describe(proposal: ProposalSummary): string {
  const date = proposal.presentationDate;
  if (date === null) return '발표일을 아직 정하지 않았어요';
  const tail = proposal.status === 'COMPLETED' ? '지난 발표' : formatDday(countDaysUntil(date));
  return `발표 ${formatMonthDay(date)} · ${tail}`;
}

export function ProposalSwitch({ proposalId }: ProposalSwitchProps) {
  const { data } = useProposalsQuery();
  const [isCreating, setIsCreating] = useState(false);
  const [isEditing, setIsEditing] = useState(false);

  const proposals = sortForSwitch(data ?? []);
  const current = proposals.find((item) => item.id === proposalId);
  if (current === undefined) return null; // 목록을 받는 중이거나 없는 제안

  const date = current.presentationDate;
  const chipText =
    date === null ? current.title : `${current.title} · 발표 ${formatMonthDay(date)}`;

  return (
    <>
      <Menu label={`${chipText} ⌄`} triggerClassName={styles.switch} align="left" size="wide">
        {proposals.map((proposal) => (
          <MenuItem
            key={proposal.id}
            to={paths.home(proposal.id)}
            isSelected={proposal.id === proposalId}
          >
            <span className={styles.row}>
              <span className={styles.body}>
                <span className={styles.name}>{proposal.title}</span>
                <span className={styles.meta}>{describe(proposal)}</span>
              </span>
              {proposal.id === proposalId && <span className={styles.now}>보는 중</span>}
            </span>
          </MenuItem>
        ))}

        <hr className={styles.line} />

        <MenuItem tone="primary" onClick={() => setIsCreating(true)}>
          + 새 제안 만들기
        </MenuItem>
        <MenuItem onClick={() => setIsEditing(true)}>이 제안 정보 수정</MenuItem>
        <MenuItem to={paths.proposals()}>내 제안 전체 보기</MenuItem>
      </Menu>

      {isCreating && <NewProposalDialog onClose={() => setIsCreating(false)} />}
      {isEditing && (
        <EditProposalDialog proposalId={proposalId} onClose={() => setIsEditing(false)} />
      )}
    </>
  );
}
