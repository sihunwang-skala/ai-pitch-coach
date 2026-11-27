// pages/Qa/components/QaLocked.tsx — 질의응답 연습 잠김 화면 (피그마 '질의응답 연습 잠김 상태 (발표 0회)')
// 발표 리허설을 한 번도 안 했을 때 시작 전 화면 대신 보여 줌: 자물쇠 + 안내 + 네 단계 + 버튼 둘
import { useNavigate } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import styles from './QaLocked.module.css';

// 네 단계와 지금 상태 — 화면에 보이는 순서 그대로. isCurrent: 지금 해야 하는 단계(바탕이 조금 진함)
const STEPS = [
  { title: '1. 발표 스크립트', chip: '언제든 가능', tone: shared.good, isCurrent: false },
  { title: '2. 자료 올리기', chip: '언제든 가능', tone: shared.good, isCurrent: false },
  { title: '3. 발표 리허설', chip: '0회 · 1번 이상 필요', tone: shared.warn, isCurrent: true },
  { title: '4. 질의응답 연습', chip: '잠김', tone: shared.neutral, isCurrent: false },
];

export function QaLocked({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();

  // '발표 리허설 하러 가기'를 눌렀을 때
  function handleGoRehearsal() {
    navigate(paths.rehearsal(proposalId));
  }

  // '스크립트 먼저 쓰기'를 눌렀을 때
  function handleGoScript() {
    navigate(paths.script(proposalId));
  }

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="질의응답 연습은 발표를 한 번 한 뒤에 열려요"
      subtitle="발표 리허설을 1번 이상 끝내야 그 내용으로 질문을 만들 수 있어요."
    >
      <section className={styles.card}>
        <span className={styles.iconWrap} aria-hidden="true">
          {/* 자물쇠 (28px) */}
          <svg viewBox="0 0 28 28" width="28" height="28" fill="none">
            <path
              d="M8.16667 12.8333V9.33333C8.16667 7.78624 8.78125 6.30251 9.87521 5.20854C10.9692 4.11458 12.4529 3.5 14 3.5C15.5471 3.5 17.0308 4.11458 18.1248 5.20854C19.2188 6.30251 19.8333 7.78624 19.8333 9.33333V12.8333M7 12.8333H21V23.3333H7V12.8333Z"
              stroke="currentColor"
              strokeWidth="2.33333"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </span>
        <h2 className={styles.title}>아직 질의응답 연습을 시작할 수 없어요</h2>
        <p className={styles.text}>
          발표 리허설을 한 번 끝내면 바로 열려요. 발표 스크립트와 자료 올리기는 지금도 자유롭게 오갈
          수 있어요.
        </p>
        <ol className={styles.steps}>
          {STEPS.map((step) => (
            <li
              key={step.title}
              className={`${styles.step} ${step.isCurrent ? styles.current : ''}`}
            >
              <strong className={styles.stepTitle}>{step.title}</strong>
              <span className={`${shared.chip} ${step.tone}`}>{step.chip}</span>
            </li>
          ))}
        </ol>
        <div className={shared.actions}>
          <button type="button" className={shared.primary} onClick={handleGoRehearsal}>
            발표 리허설 하러 가기
          </button>
          <button type="button" className={shared.outline} onClick={handleGoScript}>
            스크립트 먼저 쓰기
          </button>
        </div>
      </section>
    </PageHero>
  );
}
