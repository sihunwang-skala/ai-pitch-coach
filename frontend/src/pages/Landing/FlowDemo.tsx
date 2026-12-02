// pages/Landing/FlowDemo.tsx — 랜딩 첫 화면의 흐름 데모 (피그마 v3-C figure.product-preview)
// 위에 4단계 막대, 아래에 그 단계 장면. 단계마다 막대가 차오르고 다 차면 다음 장면으로 (피그마 '② 흐름 데모: 4장면 애니메이션')
// 단계 이름을 누르면 그 장면으로 감. 움직임을 줄이도록 설정한 사용자에게는 저절로 넘기지 않음
// 장면 안의 제안·키워드·숫자는 모두 가상 예시 (실제 자료 아님)
import { useEffect, useState } from 'react';
import styles from './LandingPage.module.css';

const SCENE_MS = 4500; // 한 장면을 보여 주는 시간 (막대가 차오르는 시간과 같음)

const STEPS = ['자료 올리기', '발표 스크립트 (선택)', '발표 리허설', '리포트 · 질의응답'] as const;

function prefersReducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
}

export function FlowDemo() {
  const [scene, setScene] = useState(0);
  const [auto, setAuto] = useState(() => !prefersReducedMotion()); // 누르면 그 장면에서 멈춤

  useEffect(() => {
    if (!auto) return;
    const timer = setTimeout(() => setScene((value) => (value + 1) % STEPS.length), SCENE_MS);
    return () => clearTimeout(timer);
  }, [scene, auto]);

  function choose(index: number) {
    setAuto(false);
    setScene(index);
  }

  return (
    <figure className={styles.preview} aria-label="쓰는 흐름 미리 보기 (가상 예시)">
      <ol className={styles.flowSteps}>
        {STEPS.map((label, index) => (
          <li key={label}>
            <button
              type="button"
              className={`${styles.flowStep} ${index === scene ? styles.flowStepOn : ''}`}
              aria-current={index === scene ? 'step' : undefined}
              onClick={() => choose(index)}
            >
              <span className={styles.flowLabel}>
                {index + 1} {label}
              </span>
              <span className={styles.track} aria-hidden="true">
                <span
                  // 지금 장면은 막대가 차오르고(자동일 때), 지난 장면은 다 찬 채로
                  key={`${scene}-${auto}`}
                  className={`${styles.fill} ${
                    index < scene || (index === scene && !auto)
                      ? styles.fillFull
                      : index === scene
                        ? styles.fillRun
                        : ''
                  }`}
                  style={{ animationDuration: `${SCENE_MS}ms` }}
                />
              </span>
            </button>
          </li>
        ))}
      </ol>

      {/* 저절로 넘어가는 동안에는 읽지 않고, 직접 고른 장면만 읽어 줌 */}
      <div className={styles.stage} aria-live={auto ? 'off' : 'polite'}>
        {scene === 0 && <SceneUpload />}
        {scene === 1 && <SceneScript />}
        {scene === 2 && <SceneRehearsal />}
        {scene === 3 && <SceneReport />}
      </div>
    </figure>
  );
}

function SceneHead({ title, text }: { title: string; text: string }) {
  return (
    <div className={styles.sceneHead}>
      <strong className={styles.sceneTitle}>{title}</strong>
      <span className={styles.sceneText}>{text}</span>
    </div>
  );
}

// ① 자료 올리기: 왼쪽 올리기 칸(파일 하나) + 오른쪽 뽑은 핵심 키워드
function SceneUpload() {
  const keywords = [
    'TCO 30% 절감',
    '무중단 전환',
    '보안 인증(ISMS-P)',
    '24시간 관제',
    '3단계 구축',
    '전담 PM',
  ];
  return (
    <div className={styles.scene}>
      <SceneHead title="자료 올리기" text="PPT를 올리면 꼭 말해야 할 키워드를 뽑아요." />
      <div className={styles.sceneRow}>
        <div className={styles.dropzone}>
          <div className={styles.file}>
            <span className={styles.fileIcon}>PPT</span>
            <span className={styles.fileBody}>
              <strong>신사업_제안_발표.pptx</strong>
              <span>18장</span>
            </span>
          </div>
          <span className={styles.fileBar} />
          <span className={styles.dropHint}>PPT를 여기에 끌어다 놓으세요</span>
        </div>
        <div className={styles.sceneSide}>
          <strong className={styles.sideTitle}>핵심 키워드</strong>
          <ul className={styles.chips}>
            {keywords.map((keyword) => (
              <li key={keyword} className={styles.chip}>
                {keyword}
              </li>
            ))}
          </ul>
          <p className={styles.sideNote}>키워드 6개를 찾았어요. 직접 더하거나 뺄 수 있어요.</p>
        </div>
      </div>
    </div>
  );
}

// ② 발표 스크립트: 왼쪽 장표 세 장 + 오른쪽 7장 스크립트 초안
function SceneScript() {
  return (
    <div className={styles.scene}>
      <SceneHead
        title="발표 스크립트 (선택)"
        text="발표자 노트를 장표마다 스크립트 초안으로 가져와요. 영상을 바로 올릴 거라면 건너뛰어도 돼요."
      />
      <div className={styles.sceneRow}>
        <ul className={styles.thumbs}>
          {['6장', '7장', '8장'].map((page) => (
            <li key={page} className={`${styles.thumb} ${page === '7장' ? styles.thumbOn : ''}`}>
              {page}
            </li>
          ))}
        </ul>
        <article className={styles.script}>
          <strong className={styles.sideTitle}>7장 · 구축 방식</strong>
          <span className={styles.line} />
          <span className={styles.line} />
          <span className={`${styles.line} ${styles.lineShort}`} />
          <div className={styles.chips}>
            <span className={styles.chip}>3단계 구축</span>
            <span className={`${styles.chip} ${styles.chipWarn}`}>키워드 5 / 6 반영</span>
          </div>
          <span className={styles.sideNote}>예상 14:10 · 제한 15:00</span>
        </article>
      </div>
    </div>
  );
}

// ③ 발표 리허설: 왼쪽 녹화 화면 + 오른쪽 실시간 지표 + 아래 문제 구간
function SceneRehearsal() {
  return (
    <div className={styles.scene}>
      <SceneHead
        title="발표 리허설"
        text="실시간으로 발표하거나 찍어 둔 영상을 올리면, 말하는 동안 생긴 문제를 찾아요."
      />
      <div className={styles.sceneRow}>
        <div className={styles.video}>
          <span className={styles.rec}>REC 06:58</span>
          <span className={styles.person} aria-hidden="true" />
        </div>
        <div className={styles.sceneSide}>
          <ul className={styles.kpis}>
            <li className={styles.kpi}>
              <span>말 빠르기</span>
              <strong>328 음절/분</strong>
              <span className={`${styles.chip} ${styles.chipWarn}`}>범위 밖</span>
            </li>
            <li className={styles.kpi}>
              <span>채움말</span>
              <strong>7회</strong>
            </li>
            <li className={styles.kpi}>
              <span>핵심 키워드</span>
              <strong>4 / 6</strong>
            </li>
          </ul>
          <div className={styles.timeline}>
            <span className={styles.sideNote}>발표 시간</span>
            <span className={styles.timeTrack}>
              <span className={styles.timeMarkWarn} style={{ left: '42%' }} />
              <span className={styles.timeMarkBad} style={{ left: '68%' }} />
            </span>
            <span className={styles.timeLabels}>
              <span>7장 · 말이 빨라요</span>
              <span>11장 · 키워드 빠짐</span>
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

// ④ 리포트 · 질의응답: 위 숫자 셋 + 먼저 고칠 것 + 평가위원 질문
function SceneReport() {
  return (
    <div className={styles.scene}>
      <SceneHead
        title="리포트 · 질의응답 연습"
        text="무엇부터 고칠지 알려 주고, 평가위원이 물어볼 질문으로 답변을 연습해요."
      />
      <div className={styles.sceneRow}>
        <ul className={styles.kpis}>
          <li className={styles.kpi}>
            <span>핵심 키워드</span>
            <strong>5 / 6</strong>
          </li>
          <li className={styles.kpi}>
            <span>발표 시간</span>
            <strong>16:20</strong>
          </li>
          <li className={styles.kpi}>
            <span>발표 점수</span>
            <strong>3.9 / 5</strong>
          </li>
        </ul>
        <div className={styles.sceneSide}>
          <div className={styles.insight}>
            <span className={`${styles.chip} ${styles.chipBad}`}>먼저 고칠 것</span>
            <strong>‘보안 인증(ISMS-P)’ 키워드를 말하지 않았어요</strong>
          </div>
          <div className={styles.question}>
            <span className={styles.sideNote}>평가위원 질문</span>
            <strong>ISMS-P 인증 범위에 이번 사업 구간이 포함되나요?</strong>
            <span className={styles.fakeButton}>약한 질문 3개 다시 연습</span>
          </div>
        </div>
      </div>
    </div>
  );
}
