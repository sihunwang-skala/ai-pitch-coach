// pages/Documents/components/NextStepCard.tsx — '다음 단계' 카드 (피그마 section.card.next)
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { getNextStepTitle } from '../sideCards';
import styles from './cards.module.css';

interface NextStepCardProps {
  proposalId: number;
  hasSlides: boolean; // 발표 자료를 올렸는지
  proposalNotice: string | null; // 제안서가 없을 때 안내 (질의응답 연습을 못 함). 있으면 null
}

export function NextStepCard({ proposalId, hasSlides, proposalNotice }: NextStepCardProps) {
  const navigate = useNavigate();

  function handleGoScript() {
    navigate(paths.script(proposalId));
  }

  function handleGoRehearsal() {
    navigate(paths.rehearsal(proposalId));
  }

  return (
    <section className={`${styles.card} ${styles.next}`}>
      <p className={styles.eyebrow}>다음 단계</p>
      <h2 className={styles.title}>{getNextStepTitle(hasSlides)}</h2>
      {/* 제안서는 질의응답 연습에만 필요함 — 스크립트 초안(발표 자료만 씀)과 발표 리허설(제안서 없이도 녹화·분석됨)은 막지 않음 */}
      {proposalNotice !== null && <p className={styles.notice}>{proposalNotice}</p>}
      {/* 스크립트 초안은 발표 자료가 있어야 만들 수 있음 */}
      <button
        type="button"
        className={`${shared.primary} ${styles.wide}`}
        disabled={!hasSlides}
        onClick={handleGoScript}
      >
        스크립트 초안 만들기
      </button>
      <button
        type="button"
        className={`${shared.outline} ${styles.wide}`}
        onClick={handleGoRehearsal}
      >
        발표 리허설 하러 가기
      </button>
    </section>
  );
}
