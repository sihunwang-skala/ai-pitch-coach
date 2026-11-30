// pages/Documents/components/NextStepCard.tsx — '다음 단계' 카드 (피그마 section.card.next)
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { getNextStepTitle } from '../sideCards';
import styles from './cards.module.css';

interface NextStepCardProps {
  proposalId: number;
  hasSlides: boolean; // 발표 자료를 올렸는지
}

export function NextStepCard({ proposalId, hasSlides }: NextStepCardProps) {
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
