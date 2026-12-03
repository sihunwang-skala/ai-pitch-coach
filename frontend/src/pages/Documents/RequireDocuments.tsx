// pages/Documents/RequireDocuments.tsx — 자료가 있어야 들어가는 화면의 문 (발표 리허설 · 발표 스크립트)
// 빠진 자료가 있으면 화면 대신 안내 + 자료 올리기 버튼. 상단 메뉴나 주소로 바로 들어와도 막힘 (판단은 getDocumentNotice)
// 장치 확인 화면은 뜨자마자 카메라·마이크 권한을 묻기 때문에, 화면을 그리기 전에 문서 목록부터 봄
import { useState, type ReactNode } from 'react';
import { useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { useDocumentsQuery } from '@/queries/documents';
import { parseId } from '@/utils/params';
import { getDocumentNotice, type DocumentNeed } from './documentRows';
import { useRequirementContext } from './useRequirementContext';
import styles from './RequireDocuments.module.css';

// 질의응답은 시작 전 화면이 직접 안내해서 여기서는 리허설·스크립트만
type GatedNeed = Exclude<DocumentNeed, 'qa'>;

// 막혔을 때 제목 — 원래 화면의 제목과 같게
const TITLES: Record<GatedNeed, string> = {
  rehearsal: '발표 리허설',
  script: '발표 스크립트',
};

interface RequireDocumentsProps {
  need: GatedNeed;
  // 자료 목록을 확인하는 동안 보여 줄 회색 자리 — 들어갈 화면과 같은 모양 (도는 표시 대신, 12/3 인서 님)
  // 예: 발표 스크립트는 스크립트 화면의 회색 자리를 그대로 → 확인이 끝나 화면이 바뀌어도 회색 자리가 이어짐
  loading: (proposalId: number) => ReactNode;
  children: ReactNode;
}

export function RequireDocuments({ need, loading, children }: RequireDocumentsProps) {
  const proposalId = parseId(useParams().proposalId);
  // 제안 번호가 이상하면 원래 화면이 '없는 화면'을 보여 줌
  if (proposalId === null) return children;
  return (
    <Gate proposalId={proposalId} need={need} loading={loading}>
      {children}
    </Gate>
  );
}

function Gate({
  proposalId,
  need,
  loading,
  children,
}: RequireDocumentsProps & { proposalId: number }) {
  const navigate = useNavigate();
  const documents = useDocumentsQuery(proposalId);
  const requirement = useRequirementContext(proposalId); // 제안 전략마다 필수 자료가 다름 (12/3)
  const notice =
    documents.data === undefined || requirement.isPending
      ? null
      : getDocumentNotice(documents.data, need, requirement.context);
  // 한 번 통과하면 그대로 둠 — 녹화하는 중에 문서 목록을 다시 받아도 화면이 갑자기 바뀌지 않게
  const [isPassed, setIsPassed] = useState(false);
  if (!isPassed && documents.data !== undefined && !requirement.isPending && notice === null)
    setIsPassed(true);

  if (isPassed) return children;
  if (documents.isPending || requirement.isPending) return loading(proposalId);
  // 목록을 못 받았으면 막지 않음 (원래 화면이 스스로 오류를 보여 줌)
  if (notice === null) return children;

  return (
    <PageHero eyebrow={<ProposalSwitch proposalId={proposalId} />} title={TITLES[need]}>
      <section className={styles.card}>
        <p className={styles.notice} role="status">
          {notice}
        </p>
        <button
          type="button"
          className={shared.primary}
          onClick={() => navigate(paths.documents(proposalId))}
        >
          자료 올리기로 가기
        </button>
      </section>
    </PageHero>
  );
}
