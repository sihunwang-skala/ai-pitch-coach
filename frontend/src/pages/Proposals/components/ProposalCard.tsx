// src/pages/Proposals/components/ProposalCard.tsx — 내 제안 목록의 진행 중 카드 하나 (피그마 v4)
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Badge, Button, Menu, MenuItem } from '@/components';
import { paths } from '@/paths';
import type { ProposalSummary } from '@/types/api';
import {
  countDaysUntil,
  formatDday,
  formatKoreanDate,
  formatMonthDay,
  formatTime,
} from '@/utils/date';
import { DeleteProposalDialog } from './DeleteProposalDialog';
import { EditProposalDialog } from './EditProposalDialog';
import styles from './ProposalCard.module.css';

// v4의 준비 단계 4개 (상단 메뉴 순서와 같음)
const FLOW_STEPS = ['자료 올리기', '발표 스크립트', '발표 리허설', '질의응답 연습'];

// TODO: 서버의 currentStep은 아직 예전 6단계(개요~질의응답 준비) 기준이라 4단계로 눌러서 보여 줌.
// 백엔드가 v4 단계(1~4)로 바꾸면 이 함수는 지우고 값을 그대로 씀
function toFlowStep(currentStep: number): number {
  return Math.min(currentStep, FLOW_STEPS.length);
}

interface ProposalCardProps {
  proposal: ProposalSummary;
  isNearest?: boolean; // 발표일이 가장 가까운 제안이면 D-day를 진한 색으로 (피그마 v3)
}

export function ProposalCard({ proposal, isNearest = false }: ProposalCardProps) {
  const navigate = useNavigate();
  const flowStep = toFlowStep(proposal.currentStep);
  const [dialog, setDialog] = useState<'edit' | 'delete' | null>(null); // 열려 있는 창

  return (
    <article className={styles.card}>
      <header className={styles.header}>
        {proposal.presentationDate !== null && (
          <span className={`${styles.dday} ${isNearest ? styles.ddayNearest : ''}`}>
            {formatDday(countDaysUntil(proposal.presentationDate))}
          </span>
        )}
        <span className={styles.date}>
          {proposal.presentationDate !== null
            ? `발표일 ${formatKoreanDate(proposal.presentationDate)}`
            : '발표일을 아직 정하지 않았어요'}
        </span>
        {/* 오른쪽 위 점 세 개 — 이 제안 고치기·지우기 */}
        <div className={styles.more}>
          <Menu label="⋯" triggerClassName={styles.moreButton}>
            <MenuItem onClick={() => setDialog('edit')}>제안 정보 수정</MenuItem>
            <MenuItem tone="danger" onClick={() => setDialog('delete')}>
              이 제안 삭제
            </MenuItem>
          </Menu>
        </div>
      </header>

      <h2 className={styles.title}>{proposal.title}</h2>
      <p className={styles.client}>
        {proposal.clientName !== null ? `발주처 ${proposal.clientName}` : '발주처 없음'}
      </p>

      <div className={styles.progress}>
        <ol className={styles.steps} aria-label={`${FLOW_STEPS.length}단계 중 ${flowStep}단계`}>
          {FLOW_STEPS.map((label, index) => {
            const stepNo = index + 1;
            const state =
              stepNo < flowStep ? styles.done : stepNo === flowStep ? styles.current : '';
            return (
              <li key={label} className={`${styles.step} ${state}`}>
                {stepNo < flowStep ? '✓' : stepNo}
              </li>
            );
          })}
        </ol>
        <p className={styles.progressText}>
          {flowStep}단계 {FLOW_STEPS[flowStep - 1]}
        </p>
      </div>

      <div className={styles.chips}>
        {proposal.latestScore !== null ? (
          <Badge level={null} text={`발표 점수 ${proposal.latestScore} / 5`} />
        ) : (
          <Badge level={null} text="리허설 전" />
        )}
      </div>

      <footer className={styles.footer}>
        <span className={styles.lastWorked}>
          마지막 작업 {formatMonthDay(proposal.lastWorkedAt)} {formatTime(proposal.lastWorkedAt)}
        </span>
        <Button variant="primary" onClick={() => navigate(paths.home(proposal.id))}>
          이어서 하기 →
        </Button>
      </footer>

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
