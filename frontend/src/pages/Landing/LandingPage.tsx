// pages/Landing/LandingPage.tsx — 랜딩 페이지 (로그인 전 첫 주소 '/') · 시안 D '하늘색 첫 화면 + 받침대 위 화면'
// 처음 화면(위에 알약 줄, 가운데 제목, 받침대 위 리포트 화면 — 스크롤하면 화면이 올라와 섬) → 점선 아래 한눈에 보기
// → 사용 방법(왼쪽 글을 내리면 오른쪽 화면이 단계마다 바뀜) → 올리고 · 말해 보고 · 고쳐요(스크롤하면 원이 그려짐)
// → 기능(크기가 다른 카드) → 질문 예시 → 시작하기 → 바닥글
// 헤더 메뉴의 '사용 방법' · '기능'은 주소 끝(#how · #features)으로 이 화면의 그 칸까지 내려옴 (PublicLayout)
// 화면 예시 안의 제안·키워드·숫자·질문은 모두 가상 예시 (실제 자료 아님)
import { useEffect } from 'react';
import { Link, useLocation } from 'react-router';
import glassQ from '@/assets/glass-q.png';
import { paths } from '@/paths';
import { FeatureIcon } from './FeatureIcon';
import { ReportPreview } from './ReportPreview';
import { ScrollStory } from './ScrollStory';
import styles from './LandingPage.module.css';

const QA_ROLES = ['사업·관리', '기술', '보안·법규', '가격·구매', '인력·지원', '외부 자문'];

// 처음 화면 위 알약 줄 — 가운데는 하는 일 네 가지 (리허설이 짙게)
const TASKS = ['스크립트', '리허설', '질의응답', '리포트'];

// 점선 아래 한눈에 보기
const FACTS = [
  { label: '진행', value: '네 단계' },
  { label: 'AI 평가위원', value: '6명' },
  { label: '발표 점수', value: '100점 만점' },
  { label: '무료', value: '첫 분석 2회' },
];

export function LandingPage() {
  const { hash, key } = useLocation();

  // 주소에 #how · #features가 있으면 그 칸으로 내려감 (헤더 메뉴). 화면 전체가 아니라 본문 칸이 스크롤돼서 직접 옮김
  // key도 같이 봐서, 같은 메뉴를 다시 눌러 hash가 그대로여도 누를 때마다 내려감
  useEffect(() => {
    if (hash === '') return;
    document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash, key]);

  function showHow() {
    document.getElementById('how')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  return (
    <div className={styles.page}>
      <section className={styles.sky}>
        <div className={styles.tagRow} aria-hidden="true">
          <span className={styles.tagGroup}>
            <span className={styles.tag}>제안 발표</span>
            <span className={styles.tag}>혼자 연습</span>
          </span>
          <span className={styles.segment}>
            {TASKS.map((task) => (
              <span
                key={task}
                className={task === '리허설' ? styles.segmentOn : styles.segmentItem}
              >
                {task}
              </span>
            ))}
          </span>
          <span className={styles.tagGroup}>
            <span className={styles.tag}>AI 평가위원</span>
            <span className={styles.tag}>회차 비교</span>
          </span>
        </div>

        <div className={styles.heroMain}>
          <h1 className={styles.heroTitle}>
            <span className={styles.thin}>제안 발표 연습은 단순하게,</span>
            <span className={styles.serif}>질문까지 한 번에.</span>
          </h1>
          <p className={styles.heroText}>
            PPT를 올리면 발표자 노트로 스크립트 초안을 만들고, 꼭 말해야 할 키워드를 빠뜨리지
            않았는지 발표 영상에서 확인해 드려요.
          </p>
          <div className={styles.heroActions}>
            <Link className={styles.primary} to={paths.start()}>
              무료로 시작하기
            </Link>
            <button type="button" className={styles.ghost} onClick={showHow}>
              어떻게 쓰는지 보기
            </button>
          </div>
          <p className={styles.note}>첫 분석 2회는 무료예요</p>
        </div>

        <ReportPreview />
      </section>

      <section className={styles.facts} aria-label="원큐 한눈에 보기">
        <p className={styles.factsLead}>
          원큐를
          <br />
          한눈에 보면
        </p>
        <dl className={styles.factList}>
          {FACTS.map((fact) => (
            <div key={fact.label} className={styles.fact}>
              <dt>{fact.label}</dt>
              <dd>{fact.value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="how" className={styles.section}>
        <div className={styles.sectionHead}>
          <h2 className={styles.sectionTitle}>
            <span className={styles.thin}>네 단계로 진행돼요.</span>
            <span className={styles.serif}>순서는 오가도 괜찮아요.</span>
          </h2>
        </div>
        <ScrollStory />
      </section>

      <section className={styles.orbitSection}>
        <div className={styles.orbit} aria-hidden="true">
          <svg className={styles.arc} viewBox="0 0 400 400">
            <circle className={styles.arcTrack} cx="200" cy="200" r="184" />
            <circle className={styles.arcLine} cx="200" cy="200" r="184" pathLength={100} />
          </svg>
          <span className={styles.orbitCore}>
            <img className={styles.orbitLogo} src={glassQ} alt="" />
          </span>
          <span className={`${styles.orbitChip} ${styles.orbitChipTop}`}>
            <span className={styles.dot} />
            키워드 4개 다 말함
          </span>
          <span className={`${styles.orbitChip} ${styles.orbitChipBottom}`}>
            <span className={styles.dot} />
            3회차 · +6점
          </span>
        </div>
        <div className={styles.verbsSide}>
          <h2 className={styles.verbs}>
            <span className={`${styles.verb} ${styles.verb1} ${styles.serif}`}>올리고,</span>
            <span className={`${styles.verb} ${styles.verb2}`}>말해 보고,</span>
            <span className={`${styles.verb} ${styles.verb3}`}>고쳐요.</span>
          </h2>
          <p className={styles.verbsText}>
            자료를 올리고, 리허설로 말해 보고, 리포트를 보고 고쳐서 다시 해 보면 돼요. 회차가 쌓이면
            무엇이 나아졌는지 같이 보여 줘요.
          </p>
        </div>
      </section>

      <section id="features" className={styles.section}>
        <ul className={styles.bento}>
          <li className={`${styles.card} ${styles.cardWide} ${styles.rise}`}>
            <span className={styles.cardLabel}>
              <span className={styles.cardIcon} aria-hidden="true">
                <FeatureIcon kind="lines" />
              </span>
              핵심 키워드 확인
            </span>
            <h3 className={styles.cardTitle}>
              <span className={styles.thin}>스크립트에는 있는데</span>{' '}
              <span className={styles.bold}>발표에선 빠진 말</span>
            </h3>
            <p className={styles.script}>
              저희는 <mark className={styles.said}>상담 이력</mark>을 한 화면에 모아, 상담원이 고객
              질문에 바로 답하게 합니다. 개인정보는{' '}
              <mark className={styles.missed}>보안 인증(ISMS-P)</mark> 기준으로 관리하고, 구축은{' '}
              <mark className={styles.said}>6개월</mark> 안에 마칩니다.
            </p>
            <p className={styles.cardNote}>
              <span className={styles.dot} aria-hidden="true" /> ‘보안 인증(ISMS-P)’은 스크립트에
              있지만 발표에서는 말하지 않았어요 · 예시
            </p>
          </li>

          <li className={`${styles.card} ${styles.cardDark} ${styles.cardNarrow} ${styles.rise}`}>
            <p className={styles.statement}>
              <span className={styles.thin}>덜 더듬고,</span>
              <span className={styles.serif}>더 또렷하게.</span>
            </p>
            <p className={styles.cardTextOnDark}>
              군말 · 말 빠르기 · 시선 · 키워드를 장표마다 짚어 줘요. 고칠 점을 누르면 그 시각의 내
              발표로 바로 가요.
            </p>
            <span className={styles.brandPill}>
              <span className={styles.brandMark} aria-hidden="true">
                <img className={styles.brandMarkImage} src={glassQ} alt="" />
              </span>
              원큐
            </span>
          </li>

          <li className={`${styles.card} ${styles.cardHalf} ${styles.rise}`}>
            <span className={styles.cardLabel}>
              <span className={styles.cardIcon} aria-hidden="true">
                <FeatureIcon kind="doc" />
              </span>
              PPT로 시작하는 스크립트
            </span>
            <p className={styles.before}>
              <s>음,</s> 저희 시스템은 <s>어,</s> 상담 이력을 <s>그러니까</s> 통합해서…
            </p>
            <p className={styles.after}>→ 저희 시스템은 상담 이력을 한 화면에 모읍니다.</p>
            <p className={styles.cardNote}>
              발표자 노트를 장표마다 초안으로 가져오고, AI 코치와 같이 다듬어요 · 예시
            </p>
          </li>

          <li id="report" className={`${styles.card} ${styles.cardHalf} ${styles.rise}`}>
            <span className={styles.cardLabel}>
              <span className={styles.dot} aria-hidden="true" />
              회차 비교
            </span>
            <div
              className={styles.rounds}
              role="img"
              aria-label="회차별 발표 점수 예시: 1회차 66점, 2회차 74점, 3회차 80점"
            >
              {[
                { label: '1회차', score: 66 },
                { label: '2회차', score: 74 },
                { label: '3회차', score: 80 },
              ].map((round, index) => (
                <div key={round.label} className={styles.round}>
                  <span className={styles.roundScore}>{round.score}</span>
                  <span
                    className={`${styles.roundBar} ${styles[`roundBar${index + 1}`]}`}
                    style={{ height: `${(round.score - 40) * 3}px` }}
                  />
                  <span className={styles.roundLabel}>{round.label}</span>
                </div>
              ))}
            </div>
            <p className={styles.cardNote}>회차마다 점수와 항목이 어떻게 달라졌는지 봐요 · 예시</p>
          </li>
        </ul>
      </section>

      <section id="qa" className={styles.section}>
        <div className={styles.qa}>
          <div className={`${styles.card} ${styles.cardDark} ${styles.rise}`}>
            <span className={styles.cardLabelOnDark}>
              <span className={styles.cardIconOnDark} aria-hidden="true">
                <FeatureIcon kind="mic" />
              </span>
              AI 평가위원 질의응답
            </span>
            <p className={styles.bigCount}>
              6<span className={styles.bigCountUnit}>명</span>
            </p>
            <ul className={styles.roles} aria-label="AI 평가위원">
              {QA_ROLES.map((role) => (
                <li key={role}>{role}</li>
              ))}
            </ul>
            <p className={styles.cardTextOnDark}>
              발표 내용과 관련 있는 위원이 음성으로 물어요. 리허설을 한 번 끝내면 열려요.
            </p>
          </div>

          <figure className={`${styles.quoteCard} ${styles.rise}`}>
            <span className={styles.quoteMark} aria-hidden="true">
              ”
            </span>
            <figcaption className={styles.quoteWho}>보안·법규 위원 · 예시 질문</figcaption>
            <blockquote className={styles.quote}>
              개인정보를 보안 인증(ISMS-P) 기준으로 관리한다고 하셨는데, 구축이 끝난 뒤 운영
              단계에서는 그 기준을 어떻게 지키나요?
            </blockquote>
            <p className={styles.cardNote}>
              <span className={styles.dot} aria-hidden="true" /> 발표에서 빠뜨린 내용이 이렇게
              질문으로 나와요. 음성으로 답하면 돼요.
            </p>
          </figure>
        </div>
      </section>

      <section className={styles.ctaWrap}>
        <div className={`${styles.cta} ${styles.rise}`}>
          <h2 className={styles.ctaTitle}>
            <span className={styles.thin}>다음 발표,</span>
            <span className={styles.serif}>한 번 더 연습하고 들어가세요.</span>
          </h2>
          <Link className={styles.sand} to={paths.start()}>
            무료로 시작하기
          </Link>
          <span className={styles.ctaNote}>첫 분석 2회는 무료예요</span>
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
