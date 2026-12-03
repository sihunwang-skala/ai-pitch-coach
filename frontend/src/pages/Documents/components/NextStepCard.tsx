// pages/Documents/components/NextStepCard.tsx — '다음 단계' 카드 (피그마 section.card.next)
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import type { DocumentResponse } from '@/types/api';
import { getDocumentNotice, getMissingDocuments, type RequirementContext } from '../documentRows';
import { getNextStepTitle } from '../sideCards';
import styles from './cards.module.css';

interface NextStepCardProps {
  proposalId: number;
  documents: DocumentResponse[]; // 올린 문서 — 빠진 자료가 있으면 버튼을 끄고 버튼 아래에 안내
  requirement: RequirementContext; // 제안 전략 · 발표 대본 유무 (전략마다 필수 자료가 다름)
}

// 제목에 쓸 빠진 자료 — 스크립트·리허설 두 단계에서 빠진 것을 합침 (순서 유지, 중복 없이)
// 리허설 기준만 보면 예전 규칙(발표 자료는 스크립트에만 필수)에서 제목은 '준비됐어요'인데 스크립트 버튼은 막힘 (#322 승민 님)
function missingForNext(documents: DocumentResponse[], requirement: RequirementContext): string[] {
  const merged = [
    ...getMissingDocuments(documents, 'script', requirement),
    ...getMissingDocuments(documents, 'rehearsal', requirement),
  ];
  return merged.filter((name, index) => merged.indexOf(name) === index);
}

export function NextStepCard({ proposalId, documents, requirement }: NextStepCardProps) {
  const navigate = useNavigate();
  // 단계마다 빠진 자료 안내 (전략별 규칙은 documentRows.requiredDocuments). 다 있으면 null
  const scriptNotice = getDocumentNotice(documents, 'script', requirement);
  const rehearsalNotice = getDocumentNotice(documents, 'rehearsal', requirement);

  function handleGoScript() {
    navigate(paths.script(proposalId));
  }

  function handleGoRehearsal() {
    navigate(paths.rehearsal(proposalId));
  }

  return (
    <section className={`${styles.card} ${styles.next}`}>
      <p className={styles.eyebrow}>다음 단계</p>
      <h2 className={styles.title}>{getNextStepTitle(missingForNext(documents, requirement))}</h2>
      <button
        type="button"
        className={`${shared.primary} ${styles.wide}`}
        disabled={scriptNotice !== null}
        onClick={handleGoScript}
      >
        발표 스크립트 수정하기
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
