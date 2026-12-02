// pages/Documents/components/NextStepCard.tsx — '다음 단계' 카드 (피그마 section.card.next)
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import type { DocumentResponse } from '@/types/api';
import { getDocumentNotice, getMissingDocuments } from '../documentRows';
import { getNextStepTitle } from '../sideCards';
import styles from './cards.module.css';

interface NextStepCardProps {
  proposalId: number;
  documents: DocumentResponse[]; // 올린 문서 — 빠진 자료가 있으면 버튼을 끄고 버튼 아래에 안내
}

export function NextStepCard({ proposalId, documents }: NextStepCardProps) {
  const navigate = useNavigate();
  // 스크립트 초안은 제안서와 발표 자료, 발표 리허설은 제안서가 있어야 함 (12/2 인서 님). 다 있으면 null
  const scriptNotice = getDocumentNotice(documents, 'script');
  const rehearsalNotice = getDocumentNotice(documents, 'rehearsal');

  function handleGoScript() {
    navigate(paths.script(proposalId));
  }

  function handleGoRehearsal() {
    navigate(paths.rehearsal(proposalId));
  }

  return (
    <section className={`${styles.card} ${styles.next}`}>
      <p className={styles.eyebrow}>다음 단계</p>
      <h2 className={styles.title}>{getNextStepTitle(getMissingDocuments(documents, 'script'))}</h2>
      <button
        type="button"
        className={`${shared.primary} ${styles.wide}`}
        disabled={scriptNotice !== null}
        onClick={handleGoScript}
      >
        스크립트 초안 만들기
      </button>
      {scriptNotice !== null && <p className={styles.notice}>{scriptNotice}</p>}
      <button
        type="button"
        className={`${shared.outline} ${styles.wide}`}
        disabled={rehearsalNotice !== null}
        onClick={handleGoRehearsal}
      >
        발표 리허설 하러 가기
      </button>
      {rehearsalNotice !== null && <p className={styles.notice}>{rehearsalNotice}</p>}
    </section>
  );
}
