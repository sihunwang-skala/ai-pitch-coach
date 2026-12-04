// pages/Landing/LandingPage.tsx — 랜딩 페이지 (로그인 전 첫 주소 '/') · 팀 시안 v4를 바탕으로 옮기고 고칠 점을 반영
// 인트로(유리 Q 안으로 빨려 들어감) → 처음 화면(제목 + 실제 서비스 녹화) → 한 문장(스크롤하면 낱말이 차례로 진해짐)
// → 이용 흐름(다섯 단계, 단계마다 녹화) → 기능(꼬리질문 예시 + 녹화 일부 확대) → 시작하기 → 바닥글
// v4에서 바꾼 것: 제목 '발표 연습부터 질의응답까지, 한 번에, 원큐에.', 꼬리질문 장면 추가, 회차 비교는 리포트 단계에 묶음,
// 상단 메뉴는 앱 공통 헤더(PublicLayout)만 씀, 글꼴은 제목 Wanted Sans · 본문 Pretendard, 처음부터 거의 안 보이는 흐린 글씨 없음
// 인트로는 페이지를 열 때마다 (다시 보기 버튼으로 또 볼 수 있음). 움직임 줄이기 설정이거나 주소에 #칸이 있으면 인트로 없음
// 헤더 메뉴의 '이용 흐름' · '기능'은 주소 끝(#how · #features)으로 이 화면의 그 칸까지 내려옴
// 화면 속 제안 · 점수 · 질문은 목 데이터의 가상 예시 (실제 자료 아님)
import { Fragment, useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router';
import glassQ from '@/assets/glass-q.png';
import { paths } from '@/paths';
import { FlowSteps } from './FlowSteps';
import { HeroTour } from './HeroTour';
import { LandingFooter } from './LandingFooter';
import { LandingIntro } from './LandingIntro';
import { CLIPS, prefersReducedMotion, scrollRootOf } from './motion';
import { ZoomClip } from './ZoomClip';
import styles from './LandingPage.module.css';

type Phase = 'intro' | 'revealed' | 'done';

// 인트로는 페이지를 새로 열 때마다 한 번 — 앱 안에서 다른 화면에 갔다가 랜딩으로 돌아올 때는 다시 안 나옴
let introPlayedThisLoad = false;

// 스크롤하면 앞에서부터 차례로 진해지는 한 문장 (마지막 '한 번에'는 청록)
const STATEMENT = '자료 따로, 대본 따로, 연습 따로, 피드백 따로. 원큐에서는 처음부터 끝까지'.split(
  ' ',
);
const STATEMENT_KEY = '한 번에';
const STATEMENT_END = '이어져요.';
const STATEMENT_WORD_COUNT = STATEMENT.length + 2;

export function LandingPage() {
  const { hash, key } = useLocation();
  const pageRef = useRef<HTMLDivElement>(null);
  const statementRef = useRef<HTMLParagraphElement>(null);
  // 주소에 #how · #features가 붙어 들어오면(다른 화면에서 헤더 메뉴를 누름) 인트로 없이 바로 그 칸으로
  const [phase, setPhase] = useState<Phase>(() =>
    introPlayedThisLoad || hash !== '' || prefersReducedMotion() ? 'done' : 'intro',
  );
  const [introRun, setIntroRun] = useState(0);
  // 영상 멈추기 버튼 — 처음 화면 · 이용 흐름 · 기능 칸의 자동 재생 영상을 한꺼번에 멈추고 다시 틂
  const [videosPaused, setVideosPaused] = useState(false);
  const [litWords, setLitWords] = useState(STATEMENT_WORD_COUNT);

  // 주소에 #how · #features가 있으면 그 칸으로 내려감 (헤더 메뉴). key도 같이 봐서 같은 메뉴를 다시 눌러도 내려감
  useEffect(() => {
    if (hash === '') return;
    document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash, key]);

  // 인트로 동안은 본문 칸이 스크롤되지 않게
  useEffect(() => {
    const scroller = scrollRootOf(pageRef.current);
    if (!scroller || phase === 'done') return;
    scroller.scrollTo(0, 0);
    scroller.style.overflow = 'hidden';
    return () => {
      scroller.style.overflow = '';
    };
  }, [phase]);

  // 한 문장 — 문장이 화면 아래쪽에 들어오면 낱말이 차례로 진해지고, 화면 가운데쯤에서 다 진해짐
  useEffect(() => {
    const statement = statementRef.current;
    const scroller = scrollRootOf(statement);
    if (!statement || !scroller || prefersReducedMotion()) return;
    let frame = 0;
    const update = () => {
      frame = 0;
      const box = statement.getBoundingClientRect();
      const viewport = window.innerHeight;
      const progress = (viewport * 0.9 - box.top) / (box.height + viewport * 0.25);
      setLitWords(Math.round(Math.max(0, Math.min(1, progress)) * STATEMENT_WORD_COUNT));
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    onScroll();
    scroller.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      scroller.removeEventListener('scroll', onScroll);
    };
  }, []);

  function replayIntro() {
    setIntroRun((run) => run + 1);
    setPhase('intro');
  }

  function showHow() {
    document.getElementById('how')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  const wordClass = (index: number, extra = '') =>
    `${styles.word} ${index < litWords ? styles.wordOn : ''} ${extra}`;

  return (
    <>
      {phase !== 'done' && (
        <LandingIntro
          key={introRun}
          onReveal={() => setPhase('revealed')}
          onDone={() => {
            introPlayedThisLoad = true;
            setPhase('done');
          }}
        />
      )}
      <div className={styles.controls}>
        <button type="button" className={styles.control} onClick={replayIntro}>
          ↺ 인트로 다시 보기
        </button>
        {/* 움직임 줄이기 설정이면 영상이 처음부터 멈춰 있어서 버튼이 필요 없음 */}
        {!prefersReducedMotion() && (
          <button
            type="button"
            className={styles.control}
            onClick={() => setVideosPaused((paused) => !paused)}
          >
            {videosPaused ? '▶ 영상 재생' : '❚❚ 영상 멈추기'}
          </button>
        )}
      </div>

      <div
        ref={pageRef}
        className={`${styles.page} ${phase === 'intro' ? styles.beforeIntro : styles.revealed}`}
      >
        <header className={styles.hero}>
          <div className={styles.wrap}>
            <p className={`${styles.eyebrow} ${styles.fade}`}>제안 발표 준비 서비스</p>
            <h1 className={styles.heroTitle}>
              <span className={styles.line}>
                <span>발표 연습부터 질의응답까지,</span>
              </span>
              <span className={styles.line}>
                <span className={styles.accent}>한 번에, 원큐에.</span>
              </span>
            </h1>
            <div className={`${styles.actions} ${styles.fade} ${styles.delay2}`}>
              <Link className={styles.dark} to={paths.start()}>
                시작하기 <span className={styles.arrow}>→</span>
              </Link>
              <button type="button" className={styles.outline} onClick={showHow}>
                어떻게 쓰나요
              </button>
            </div>
            <div className={`${styles.fade} ${styles.delay3}`}>
              <HeroTour playing={phase === 'done' && !videosPaused} />
            </div>
          </div>
        </header>

        <section className={styles.statement}>
          <div className={styles.wrap}>
            <p ref={statementRef} className={styles.statementText}>
              {STATEMENT.map((word, index) => (
                <Fragment key={`${word}-${index}`}>
                  <span className={wordClass(index)}>{word}</span>{' '}
                </Fragment>
              ))}
              <span className={wordClass(STATEMENT.length, styles.wordKey)}>{STATEMENT_KEY}</span>{' '}
              <span className={wordClass(STATEMENT.length + 1)}>{STATEMENT_END}</span>
            </p>
          </div>
        </section>

        <section id="how" className={styles.section}>
          <div className={styles.wrap}>
            <div className={styles.head}>
              <p className={styles.label}>이용 흐름</p>
              <h2 className={styles.sectionTitle}>
                <span className={styles.line}>올리고, 다듬고, 연습하고,</span>
                <span className={styles.line}>확인하기까지</span>
              </h2>
              <p className={styles.headText}>
                다섯 화면이 한 줄로 이어져 있어요. 앞 단계에서 만든 것이 다음 단계에 그대로 쓰여요.
              </p>
            </div>
            <FlowSteps paused={videosPaused} />
          </div>
        </section>

        <section id="features" className={styles.section}>
          <div className={styles.wrap}>
            <div className={styles.head}>
              <p className={styles.label}>기능</p>
              <h2 className={styles.sectionTitle}>
                <span className={styles.line}>필요한 것만,</span>
                <span className={styles.line}>필요한 때에</span>
              </h2>
            </div>

            <div className={styles.bento}>
              <article className={`${styles.tile} ${styles.wide} ${styles.followUp}`}>
                <div className={styles.followUpIntro}>
                  <h3 className={styles.tileTitle}>꼬리질문</h3>
                  <p className={styles.tileText}>
                    답이 부족하면 같은 평가위원이 이어서 물어요. 더 자세히 · 근거 · 검증 · 순서 중
                    필요한 것을, 한 질문에 3번까지 파고들어요.
                  </p>
                </div>
                <figure className={styles.thread}>
                  <figcaption className={styles.threadWho}>
                    보안·법규 위원 · 질의응답 예시
                  </figcaption>
                  <ol className={styles.bubbles}>
                    <li className={styles.ask}>
                      <span className={styles.askLabel}>질문</span>
                      개인정보 보호 인증은 갖고 있나요?
                    </li>
                    <li className={styles.reply}>
                      네, 보안 인증을 보유하고 있고 매년 심사를 받습니다.
                    </li>
                    <li className={`${styles.ask} ${styles.askFollow}`}>
                      <span className={styles.askLabel}>꼬리질문 1 · 더 자세히</span>
                      접속 기록은 얼마나 보관하나요?
                    </li>
                    <li className={styles.reply}>1년 보관합니다.</li>
                  </ol>
                  <p className={styles.verdict}>
                    <span className={styles.verdictTag}>부분 맞음</span>
                    위·변조 방지 방법이 빠졌어요. 리포트에서 제안서 근거와 더 나은 답을 같이 보여
                    줘요.
                  </p>
                </figure>
              </article>

              <article className={`${styles.tile} ${styles.wide}`}>
                <h3 className={styles.tileTitle}>회차 비교</h3>
                <p className={styles.tileText}>
                  버튼 하나로 첫 회차와 비교하다가 직전 회차와 비교로 바꿔요. 점수와 그래프가 그
                  자리에서 바뀌어요.
                </p>
                <ZoomClip
                  paused={videosPaused}
                  clip={CLIPS.compare}
                  x={0.01}
                  y={0.355}
                  width={0.98}
                  height={0.385}
                  from={0.2}
                  to={5.6}
                  label="회차 비교 화면 확대: 점수와 그래프"
                />
              </article>

              <article className={`${styles.tile} ${styles.half}`}>
                <h3 className={styles.tileTitle}>실시간 지표</h3>
                <p className={styles.tileText}>
                  발표하는 동안 말 빠르기, 시선, 목소리 크기, 채움말을 계속 재요.
                </p>
                <ZoomClip
                  paused={videosPaused}
                  clip={CLIPS.live}
                  x={0.768}
                  y={0.205}
                  width={0.207}
                  height={0.7}
                  from={6.8}
                  to={14.6}
                  label="발표 리허설 화면 확대: 실시간 지표"
                />
              </article>

              <article className={`${styles.tile} ${styles.half}`}>
                <h3 className={styles.tileTitle}>AI 코치</h3>
                <p className={styles.tileText}>
                  궁금한 걸 누르면 지난 연습 기록을 근거로 바로 답해 줘요.
                </p>
                <ZoomClip
                  paused={videosPaused}
                  clip={CLIPS.script}
                  x={0.742}
                  y={0.272}
                  width={0.236}
                  height={0.47}
                  from={9}
                  to={16.6}
                  label="발표 스크립트 화면 확대: AI 코치"
                />
              </article>

              <article className={`${styles.tile} ${styles.wide}`}>
                <h3 className={styles.tileTitle}>핵심 키워드</h3>
                <p className={styles.tileText}>
                  키워드를 적고 Enter를 누르면 목록에 바로 들어가요. 스크립트와 회차 비교가 이
                  키워드를 기준으로 확인해요.
                </p>
                <ZoomClip
                  paused={videosPaused}
                  clip={CLIPS.documents}
                  x={0.015}
                  y={0.5}
                  width={0.66}
                  height={0.46}
                  from={2.4}
                  to={8.2}
                  label="자료 올리기 화면 확대: 핵심 키워드 정리"
                />
              </article>
            </div>
          </div>
        </section>

        <section className={styles.final}>
          <div className={styles.wrap}>
            <img className={styles.finalQ} src={glassQ} alt="" />
            <h2 className={styles.finalTitle}>
              <span className={styles.line}>다음 발표는</span>
              <span className={styles.line}>
                원큐로 <span className={styles.finalAccent}>한 번에.</span>
              </span>
            </h2>
            <p className={styles.finalText}>자료 올리기부터 시작해 보세요.</p>
            <Link className={styles.light} to={paths.start()}>
              시작하기 <span className={styles.arrow}>→</span>
            </Link>
          </div>
        </section>

        <LandingFooter />
      </div>
    </>
  );
}
