// pages/Landing/LandingPage.tsx — 랜딩 페이지 (로그인 전 첫 주소 '/', 피그마 v3-C '랜딩 페이지')
// 처음 화면(제목 · 시작 버튼 · 흐름 데모) → 사용 방법(네 단계) → 기능(세 가지) → 리포트 소개 → 시작하기 → 바닥글
// 헤더 메뉴의 '사용 방법' · '기능'은 주소 끝(#how · #features)으로 이 화면의 그 칸까지 내려옴 (PublicLayout)
import { useEffect } from 'react';
import { Link, useLocation } from 'react-router';
import glassQ from '@/assets/glass-q.png';
import { paths } from '@/paths';
import { FlowDemo } from './FlowDemo';
import styles from './LandingPage.module.css';

const STEPS = [
  { title: '자료 올리기', text: 'PPT와 예상 질문을 올리고, 꼭 말할 키워드를 직접 적어요.' },
  {
    title: '발표 스크립트 (선택)',
    // 초안은 PPT 발표자 노트에서 가져옴 — 장표를 읽고 AI가 쓰는 초안은 엔진 API가 아직 없음 (수정사항 #22)
    text: 'PPT의 발표자 노트를 장표별 스크립트 초안으로 가져와요. 내 말투로 고치면 돼요.',
  },
  {
    title: '발표 리허설',
    text: '실시간으로 발표하거나 영상을 올리면 키워드 · 시간 · 전달 지표를 리포트로 보여줘요.',
  },
  {
    title: '질의응답 연습',
    text: 'AI 평가위원이 음성으로 물어요. 발표 리허설을 한 번 끝내면 열려요.',
  },
];

const FEATURES = [
  {
    icon: 'doc',
    title: 'PPT로 시작하는 스크립트',
    text: '발표자 노트를 장표마다 초안으로 가져와요. 키워드가 들어갔는지 보면서 AI 코치와 같이 다듬어요.',
  },
  {
    icon: 'lines',
    title: '핵심 키워드 확인',
    text: '직접 적은 키워드가 스크립트와 발표 영상에 모두 들어갔는지 확인하고, 빠진 곳을 알려 줘요.',
  },
  {
    icon: 'mic',
    title: 'AI 평가위원 질의응답',
    text: '발표에서 빠뜨린 내용이 질문으로 나와요. 음성으로 묻고 음성으로 답해요.',
  },
] as const;

const REPORT_POINTS = [
  '발표 리포트 · 100점 만점 발표 점수, 키워드, 시간, 전달 지표',
  '질의응답 리포트 · 질문별 답변 확인',
  '회차 비교 · 회차마다 달라진 점',
];

export function LandingPage() {
  const { hash, key } = useLocation();

  // 주소에 #how · #features가 있으면 그 칸으로 내려감 (헤더 메뉴). 화면 전체가 아니라 본문 칸이 스크롤돼서 직접 옮김
  // key도 같이 봐서, 같은 메뉴를 다시 눌러 hash가 그대로여도 누를 때마다 내려감
  useEffect(() => {
    if (hash === '') return;
    document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash, key]);

  function showDemo() {
    document.getElementById('demo')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  return (
    <div className={styles.page}>
      <div className={styles.heroBg} aria-hidden="true" />
      <img className={styles.glassQ} src={glassQ} alt="" aria-hidden="true" />

      <section className={styles.hero}>
        <span className={styles.eyebrow}>✦ 제안 발표 리허설 도우미</span>
        <h1 className={styles.heroTitle}>
          제안 발표, 스크립트부터 질의응답까지
          <br />
          혼자서도 끝까지 연습하세요
        </h1>
        <p className={styles.heroText}>
          PPT를 올리면 발표자 노트로 스크립트 초안을 만들고,
          <br />꼭 말해야 할 키워드를 빠뜨리지 않았는지 발표 영상에서 확인해 드려요.
        </p>
        <div className={styles.heroActions}>
          <Link className={styles.primaryLight} to={paths.start()}>
            무료로 시작하기
          </Link>
          <button type="button" className={styles.glassButton} onClick={showDemo}>
            어떻게 쓰는지 보기
          </button>
        </div>
        <p className={styles.heroNote}>첫 분석 2회는 무료예요</p>
        <div id="demo" className={styles.demo}>
          <FlowDemo />
        </div>
      </section>

      <section id="how" className={styles.section}>
        <hgroup className={styles.hgroup}>
          <p className={styles.kicker}>사용 방법</p>
          <h2 className={styles.sectionTitle}>네 단계로 진행돼요</h2>
          <p className={styles.sectionText}>발표 스크립트와 자료 올리기는 언제든 오갈 수 있어요.</p>
        </hgroup>
        <ol className={styles.steps}>
          {STEPS.map((step, index) => (
            <li key={step.title} className={styles.step}>
              <span className={styles.stepNo}>{index + 1}</span>
              <h3 className={styles.cardTitle}>{step.title}</h3>
              <p className={styles.cardText}>{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="features" className={`${styles.section} ${styles.tinted}`}>
        <hgroup className={styles.hgroup}>
          <p className={styles.kicker}>기능</p>
          <h2 className={styles.sectionTitle}>발표 준비에 필요한 세 가지</h2>
        </hgroup>
        <ul className={styles.features}>
          {FEATURES.map((feature) => (
            <li key={feature.title} className={styles.feature}>
              <span className={styles.featureIcon} aria-hidden="true">
                <FeatureIcon kind={feature.icon} />
              </span>
              <h3 className={styles.cardTitle}>{feature.title}</h3>
              <p className={styles.cardText}>{feature.text}</p>
            </li>
          ))}
        </ul>
      </section>

      <section id="report" className={styles.section}>
        <div className={styles.split}>
          <div className={styles.splitText}>
            <p className={styles.kicker}>리포트</p>
            <h2 className={`${styles.sectionTitle} ${styles.left}`}>
              100점 만점 점수와 함께,
              <br />
              먼저 고칠 곳을 알려 줘요
            </h2>
            <p className={`${styles.sectionText} ${styles.left}`}>
              발표 점수를 100점 만점으로 보여 주고, 항목마다 무엇이 부족했는지 알려 줘요. 회차를
              거듭하며 점수와 항목이 어떻게 나아졌는지도 비교해요.
            </p>
            <ul className={styles.checks}>
              {REPORT_POINTS.map((point) => (
                <li key={point}>
                  <span className={styles.check} aria-hidden="true">
                    ✓
                  </span>
                  {point}
                </li>
              ))}
            </ul>
          </div>
          <figure className={styles.insightCard} aria-label="리포트 예시 (가상)">
            <span className={styles.badChip}>먼저 고칠 것</span>
            <strong className={styles.insightTitle}>
              ‘보안 인증(ISMS-P)’ 키워드를 말하지 않았어요
            </strong>
            <p className={styles.cardText}>
              11장을 28초 만에 넘겼어요. 이 장에서 말이 가장 빨랐어요.
            </p>
            <div className={styles.insightActions}>
              <span className={styles.fakePrimary}>스크립트 11장 열기</span>
              <span className={styles.fakeOutline}>질의응답 연습</span>
            </div>
          </figure>
        </div>
      </section>

      <section className={styles.ctaWrap}>
        <div className={styles.cta}>
          <h2 className={styles.ctaTitle}>다음 발표, 한 번 더 연습하고 들어가세요</h2>
          <p className={styles.ctaText}>첫 분석 2회는 무료예요.</p>
          <Link className={styles.primaryLight} to={paths.start()}>
            무료로 시작하기
          </Link>
        </div>
      </section>

      <footer className={styles.footer}>
        <span className={styles.footerLogo}>
          <span className={styles.footerMark} aria-hidden="true">
            <img className={styles.footerMarkImage} src={glassQ} alt="" />
          </span>
          원큐
        </span>
        <span className={styles.footerLinks}>
          <span>이용약관</span>
          <span>개인정보 처리방침</span>
          <span>문의</span>
          <span>© 2026 원큐</span>
        </span>
      </footer>
    </div>
  );
}

// 기능 카드의 작은 아이콘 (문서 · 글 줄 · 마이크)
function FeatureIcon({ kind }: { kind: (typeof FEATURES)[number]['icon'] }) {
  const common = {
    width: 20,
    height: 20,
    viewBox: '0 0 20 20',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.6,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
  };
  if (kind === 'doc') {
    return (
      <svg {...common}>
        <path d="M5 2.5h6.5L15 6v11.5H5z" />
        <path d="M11.5 2.5V6H15M7.5 10h5M7.5 13h5" />
      </svg>
    );
  }
  if (kind === 'lines') {
    return (
      <svg {...common}>
        <path d="M4 6h12M4 10h9M4 14h6" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <rect x="7.5" y="2.5" width="5" height="9" rx="2.5" />
      <path d="M4.5 9.5a5.5 5.5 0 0 0 11 0M10 15v2.5" />
    </svg>
  );
}
