// src/pages/Proposals/components/ProposalCard.tsx — 내 제안 목록의 카드 하나
import { useNavigate } from 'react-router';
import { Badge, Button, Card } from '@/components';
import { paths } from '@/paths';
import type { ProposalSummary } from '@/types/api';
import styles from './ProposalCard.module.css';

// 단계 이름 (ProposalLayout에도 같은 목록이 있음 -> 나중에 인서님과 공통으로 빼기(합치기))
const STEP_LABELS = [
  '개요',
  'RFP 분석',
  '제안 전략',
  '제안서 점검',
  '제안 발표 준비',
  '질의응답 준비',
];

// 예) "2026-11-28" 또는 "2026-11-05T14:20:00" → "11.28" / "11.05" (월.일)
// TODO 0: 문자열 자르기(.slice)와 바꾸기(.replace)로 만들기
function formatMonthDay(date: string): string {
  return date.slice(5, 10).replace('-', '.');
}

// props = 이 컴포넌트가 받는 값 (생성자 파라미터)
interface ProposalCardProps {
  proposal: ProposalSummary;
}

export function ProposalCard({ proposal }: ProposalCardProps) {
  const navigate = useNavigate(); // 다른 화면으로 이동하는 훅
  const isCompleted = proposal.status === 'COMPLETED';

  const progressText = isCompleted
    ? '모든 단계 완료'
    : `${STEP_LABELS[proposal.currentStep - 1]} 중 · ${proposal.currentStep - 1}/6 완료`;

  // ① 발표일 문구: 날짜가 없으면 null, 있으면 "제안 발표 11.28"
  const dateText =
    proposal.presentationDate === null
      ? null
      : `제안 발표 ${formatMonthDay(proposal.presentationDate)}`;

  // ② 두 칸을 배열에 넣고 → null 빼고 → " · "로 이어 붙이기
  const metaText = [proposal.clientName, dateText].filter(Boolean).join(' · ');

  return (
    <Card title={proposal.title}>
      <p className={styles.meta}>{metaText}</p>
      <p className={styles.progress}>{progressText}</p>

      <div className={styles.badges}>
        {isCompleted && <Badge level="GOOD" text="완료" />}
        {proposal.latestScore !== null && (
          <Badge level={null} text={`최근 발표 ${proposal.latestScore}점`} />
        )}
      </div>

      <div className={styles.footer}>
        <span className={styles.lastWorked}>
          마지막 작업 {formatMonthDay(proposal.lastWorkedAt)}{' '}
          {proposal.lastWorkedAt.slice(11, 16)}{' '}
        </span>
        {isCompleted ? (
          <Button variant="outline" disabled onClick={() => {}}>
            결과 보기
          </Button>
        ) : (
          <Button variant="primary" onClick={() => navigate(paths.overview(proposal.id))}>
            이어서 하기 →
          </Button>
        )}
      </div>
    </Card>
  );
}
