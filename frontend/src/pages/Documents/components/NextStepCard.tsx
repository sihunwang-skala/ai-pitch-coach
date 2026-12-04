// pages/Documents/components/NextStepCard.tsx — '다음 단계' 카드 (피그마 section.card.next)
// 빠진 자료가 있으면 버튼은 꺼진 모양만 두고, 눌렀을 때 버튼 아래에 이유가 잠깐 떴다가 사라짐 (12/4 인서 님 — 늘 떠 있는 주황 글씨는 빼기)
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import type { DocumentResponse } from '@/types/api';
import { getDocumentNotice, getMissingDocuments, type RequirementContext } from '../documentRows';
import { getNextStepTitle } from '../sideCards';
import styles from './cards.module.css';

interface NextStepCardProps {
  proposalId: number;
  documents: DocumentResponse[]; // 올린 문서 — 빠진 자료가 있으면 버튼을 끄고, 누르면 버튼 아래에 안내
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

const NOTICE_MS = 2500; // 꺼진 버튼을 눌렀을 때 안내가 떠 있는 시간 (useToast와 같음)

type Step = 'script' | 'rehearsal';

export function NextStepCard({ proposalId, documents, requirement }: NextStepCardProps) {
  const navigate = useNavigate();
  // 단계마다 빠진 자료 안내 (전략별 규칙은 documentRows.requiredDocuments). 다 있으면 null
  const scriptNotice = getDocumentNotice(documents, 'script', requirement);
  const rehearsalNotice = getDocumentNotice(documents, 'rehearsal', requirement);
  // 꺼진 버튼을 눌러 안내를 띄운 단계. 같은 버튼을 다시 누르면 count가 늘어 안내가 처음부터 다시 나타남
  const [flash, setFlash] = useState<{ step: Step; count: number } | null>(null);

  useEffect(() => {
    if (flash === null) return;
    const timer = setTimeout(() => setFlash(null), NOTICE_MS);
    return () => clearTimeout(timer);
  }, [flash]);

  function go(step: Step, notice: string | null, path: string) {
    if (notice !== null) {
      setFlash((previous) => ({ step, count: (previous?.count ?? 0) + 1 }));
      return;
    }
    navigate(path);
  }

  // 그 단계 버튼 아래에 띄울 안내. 버튼을 눌렀을 때만, 빠진 자료가 있을 때만
  function renderNotice(step: Step, notice: string | null) {
    if (notice === null || flash?.step !== step) return null;
    return (
      <p key={flash.count} className={`${styles.notice} ${styles.flash}`} role="status">
        {notice}
      </p>
    );
  }

  return (
    <section className={`${styles.card} ${styles.next}`}>
      <p className={styles.eyebrow}>다음 단계</p>
      <h2 className={styles.title}>{getNextStepTitle(missingForNext(documents, requirement))}</h2>
      <button
        type="button"
        className={`${shared.primary} ${styles.wide}`}
        aria-disabled={scriptNotice !== null}
        onClick={() => go('script', scriptNotice, paths.script(proposalId))}
      >
        발표 스크립트 수정하기
      </button>
      {renderNotice('script', scriptNotice)}
      <button
        type="button"
        className={`${shared.outline} ${styles.wide}`}
        aria-disabled={rehearsalNotice !== null}
        onClick={() => go('rehearsal', rehearsalNotice, paths.rehearsal(proposalId))}
      >
        발표 리허설 하러 가기
      </button>
      {renderNotice('rehearsal', rehearsalNotice)}
    </section>
  );
}
