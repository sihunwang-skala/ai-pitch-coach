// pages/Pricing/PricingPage.tsx — 요금 (무료 / PRO) · 랜딩(팀 시안 v4)과 같은 모양
// 옅은 회색 바탕, 가운데 큰 제목(Wanted Sans), 흰 무료 카드 + 검정 PRO 카드, 맨 아래 검정 바닥글
// 결제는 아직 없음: PRO는 '가격 준비 중'이고 버튼을 누르면 준비 중이라고만 알려 줌
import { Toast } from '@/components';
import { useToast } from '@/hooks/useToast';
import { LandingFooter } from '../Landing/LandingFooter';
import styles from './PricingPage.module.css';

const FREE_FEATURES = [
  '영상 분석 2회',
  '발표 스크립트 쓰기',
  '핵심 키워드 확인',
  '질의응답 연습 1회',
];
const PRO_FEATURES = [
  '영상 분석 횟수 제한 없음',
  '필수 항목 전달 평가 (RFP 배점 기준)',
  '회차 비교와 목표 저장',
  '리포트 내보내기',
  '질의응답 연습 횟수 제한 없음',
];

export function PricingPage() {
  const { toast, showToast } = useToast();

  return (
    <div className={styles.page}>
      <div className={styles.content}>
        <hgroup className={styles.head}>
          <p className={styles.eyebrow}>요금</p>
          <h1 className={styles.title}>
            <span className={styles.line}>무료로 시작하고,</span>
            <span className={`${styles.line} ${styles.accent}`}>필요할 때 PRO로.</span>
          </h1>
          <p className={styles.sub}>
            무료로 두 번 분석해 보고, 더 연습하고 싶을 때 PRO로 바꾸세요.
          </p>
        </hgroup>

        <div className={styles.plans}>
          <section className={styles.plan} aria-labelledby="plan-free">
            <h2 id="plan-free" className={styles.planName}>
              무료
            </h2>
            <p className={styles.price}>0원</p>
            <p className={styles.note}>지금 쓰는 요금제</p>
            <ul className={styles.features}>
              {FREE_FEATURES.map((feature) => (
                <li key={feature}>{feature}</li>
              ))}
            </ul>
            <button type="button" className={styles.outline} disabled>
              지금 쓰는 중
            </button>
          </section>

          <section className={`${styles.plan} ${styles.pro}`} aria-labelledby="plan-pro">
            <h2 id="plan-pro" className={styles.planName}>
              PRO <span className={styles.badge}>추천</span>
            </h2>
            <p className={styles.price}>가격 준비 중</p>
            <p className={styles.note}>발표를 끝까지 준비할 때</p>
            <ul className={styles.features}>
              {PRO_FEATURES.map((feature) => (
                <li key={feature}>{feature}</li>
              ))}
            </ul>
            <button
              type="button"
              className={styles.light}
              onClick={() => showToast('PRO는 가격을 준비하고 있어요. 조금만 기다려 주세요')}
            >
              PRO로 바꾸기 <span className={styles.arrow}>→</span>
            </button>
          </section>
        </div>
      </div>

      <LandingFooter />
      {toast !== null && <Toast message={toast} />}
    </div>
  );
}
