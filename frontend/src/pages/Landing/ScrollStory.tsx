// pages/Landing/ScrollStory.tsx — 랜딩 '한 흐름' 스크롤 장면 (시안 D)
// 왼쪽 글을 내리는 동안 오른쪽 화면은 멈춰 있고, 단계가 바뀔 때마다 그 단계 화면으로 서서히 바뀜
// (자료 → 스크립트 → 리허설 → 질의응답 · 꼬리질문 → 리포트)
// 움직임은 CSS(스크롤 타임라인)만 씀. 지원하지 않는 브라우저 · 움직임 줄이기 설정 · 좁은 화면에서는 단계마다 화면이 글 아래 그대로 나옴
// 화면 안의 제안·파일·키워드·숫자는 모두 가상 예시 (목 데이터와 같은 내용)
import type { ReactNode } from 'react';
import styles from './ScrollStory.module.css';

interface Step {
  label: string;
  title: ReactNode;
  text: string;
  screen: ReactNode;
}

const STEPS: Step[] = [
  {
    label: '1 · 자료 올리기',
    title: (
      <>
        PPT와 예상 질문을 올리고
        <br />꼭 말할 키워드를 적어요
      </>
    ),
    text: '제안서와 RFP는 AI 평가위원이 질문을 만드는 재료가 돼요.',
    screen: <UploadScreen />,
  },
  {
    label: '2 · 발표 스크립트 (선택)',
    title: (
      <>
        발표자 노트가
        <br />
        장표별 초안이 돼요
      </>
    ),
    text: '키워드가 들어갔는지 보면서 AI 코치와 내 말투로 다듬어요.',
    screen: <ScriptScreen />,
  },
  {
    label: '3 · 발표 리허설',
    title: (
      <>
        실제로 말해 보거나
        <br />
        영상을 올려요
      </>
    ),
    text: '키워드 · 시간 · 전달 지표를 리포트로 보여줘요.',
    screen: <RehearsalScreen />,
  },
  {
    label: '4 · 질의응답 연습',
    title: (
      <>
        AI 평가위원이 묻고
        <br />
        꼬리질문으로 파고들어요
      </>
    ),
    text: '답이 부족하면 같은 위원이 더 자세히 · 근거 · 검증을 이어서 물어요. 음성으로 답하면 돼요.',
    screen: <QaScreen />,
  },
  {
    label: '5 · 리포트',
    title: (
      <>
        점수와 함께
        <br />
        먼저 고칠 곳을 알려 줘요
      </>
    ),
    text: '고칠 점을 누르면 그 시각의 내 발표로 바로 가요.',
    screen: <ReportScreen />,
  },
];

export function ScrollStory() {
  return (
    <div className={styles.story}>
      <ol className={styles.steps}>
        {STEPS.map((step, index) => (
          <li key={step.label} className={`${styles.step} ${styles[`step${index + 1}`]}`}>
            <span className={styles.label}>{step.label}</span>
            <h3 className={styles.title}>{step.title}</h3>
            <p className={styles.text}>{step.text}</p>
            {/* 좁은 화면 · 스크롤 연출을 못 하는 브라우저에서는 단계마다 화면을 글 아래에 */}
            <div className={styles.inlineFrame} aria-hidden="true">
              {step.screen}
            </div>
          </li>
        ))}
      </ol>
      <div className={styles.stickyCol} aria-hidden="true">
        <div className={styles.ticks}>
          {STEPS.map((step, index) => (
            <span key={step.label} className={styles[`tick${index + 1}`]} />
          ))}
        </div>
        <div className={styles.frame}>
          {/* 뒤에서부터 쌓아서, 연출이 없을 때는 1단계 화면이 맨 위에 보임 */}
          {[...STEPS].reverse().map((step, reversed) => {
            const index = STEPS.length - reversed;
            return (
              <div key={step.label} className={`${styles.layer} ${styles[`layer${index}`]}`}>
                {step.screen}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function UploadScreen() {
  return (
    <>
      <div className={styles.panel}>
        <p className={styles.panelTitle}>
          1. 자료 올리기 <span className={styles.panelSub}>· 3개 중 3개 올림</span>
        </p>
        <FileRow name="제안서 (필수)" file="02_제안서_v2.pdf" />
        <FileRow name="RFP (선택)" file="01_RFP_AI상담플랫폼.pdf · 48쪽" />
        <FileRow name="발표 자료" file="발표자료_최종.pptx · 24장" last />
      </div>
      <div className={styles.panel}>
        <p className={styles.panelTitle}>2. 핵심 키워드</p>
        <div className={styles.chips}>
          <span className={styles.chip}>상담 이력 통합</span>
          <span className={styles.chip}>구축 6개월</span>
          <span className={styles.chip}>보안 인증(ISMS-P)</span>
          <span className={styles.chip}>전담 PM 배정</span>
        </div>
      </div>
    </>
  );
}

function FileRow({ name, file, last = false }: { name: string; file: string; last?: boolean }) {
  return (
    <div className={`${styles.row} ${last ? styles.rowLast : ''}`}>
      <span>
        <strong>{name}</strong>
        <br />
        <span className={styles.rowSub}>{file}</span>
      </span>
      <span className={styles.ok}>올림</span>
    </div>
  );
}

function ScriptScreen() {
  return (
    <>
      <div className={`${styles.panel} ${styles.bar}`}>
        <strong>발표 스크립트 · 11장</strong>
        <span className={styles.panelSub}>발표자 노트에서 가져옴</span>
      </div>
      <p className={`${styles.panel} ${styles.script}`}>
        저희는 <mark className={styles.said}>상담 이력</mark>을 한 화면에 모아, 상담원이 고객 질문에
        바로 답하게 합니다. 개인정보는 <mark className={styles.missed}>보안 인증(ISMS-P)</mark>{' '}
        기준으로 관리하고, 구축은 <mark className={styles.said}>6개월</mark> 안에 마칩니다.
      </p>
      <div className={styles.chips}>
        <span className={styles.chip}>상담 이력 통합 ✓</span>
        <span className={styles.chip}>구축 6개월 ✓</span>
        <span className={styles.chipMissed}>보안 인증(ISMS-P) · 발표에서 빠짐</span>
      </div>
    </>
  );
}

// 리허설 소리 막대 (높이 %)
const WAVE = [30, 70, 45, 90, 60, 35, 80, 50, 65, 40, 75, 30, 55, 85];

export function RehearsalScreen() {
  return (
    <>
      <div className={`${styles.panel} ${styles.bar}`}>
        <strong>발표 리허설 · 3회차</strong>
        <span className={styles.rec}>
          <span className={styles.recDot} />
          녹화 중 · 07:42 / 10:00
        </span>
      </div>
      <div className={styles.rehearsal}>
        <div className={styles.slide}>
          <span className={styles.panelSub}>11 / 24</span>
          <strong className={styles.slideTitle}>보안 및 개인정보 보호</strong>
          <span className={styles.line} style={{ width: '82%' }} />
          <span className={styles.line} style={{ width: '66%' }} />
          <span className={styles.line} style={{ width: '74%' }} />
        </div>
        <div className={styles.side}>
          <div className={styles.camera}>
            <span className={styles.person} />
          </div>
          <div className={`${styles.panel} ${styles.memo}`}>
            발표 노트
            <br />
            <span className={styles.memoText}>개인정보는 ISMS-P 기준으로…</span>
          </div>
        </div>
      </div>
      <div className={`${styles.panel} ${styles.wave}`}>
        {WAVE.map((value, index) => (
          <span
            key={index}
            className={index % 3 === 0 ? styles.waveBarStrong : styles.waveBar}
            style={{ height: `${value}%` }}
          />
        ))}
      </div>
    </>
  );
}

// 질의응답 화면 — 목 데이터의 보안·법규 위원 문답과 같은 내용
function QaScreen() {
  return (
    <>
      <div className={`${styles.panel} ${styles.bar}`}>
        <strong>질의응답 연습 · 보안·법규 위원</strong>
        <span className={styles.rec}>
          <span className={styles.recDot} />
          듣는 중
        </span>
      </div>
      <div className={styles.panel}>
        <p className={styles.panelSub}>질문</p>
        <p className={styles.panelTitle}>개인정보 보호 인증은 갖고 있나요?</p>
        <p className={styles.answer}>나 · 네, 보안 인증을 보유하고 있고 매년 심사를 받습니다.</p>
      </div>
      <div className={`${styles.panel} ${styles.followup}`}>
        <span className={styles.chipMissed}>꼬리질문 1 · 더 자세히</span>
        <p className={styles.panelTitle}>접속 기록은 얼마나 보관하나요?</p>
        <p className={styles.answer}>나 · 1년 보관합니다.</p>
      </div>
      <div className={`${styles.panel} ${styles.wave}`}>
        {WAVE.map((value, index) => (
          <span
            key={index}
            className={index % 3 === 0 ? styles.waveBarStrong : styles.waveBar}
            style={{ height: `${value}%` }}
          />
        ))}
      </div>
    </>
  );
}

const FIXES = [
  { title: '핵심 문장은 “음” 없이', text: '핵심 문장 직전에 군말이 들렸어요', time: '03:22' },
  { title: '‘음, 어’ 대신 잠깐 쉬기', text: '도입 15초 동안 “음”이 3번 나왔어요', time: '00:03' },
  { title: '결론에 힘 싣기', text: '주변보다 음량이 작았어요', time: '01:36' },
];

function ReportScreen() {
  return (
    <>
      <div className={`${styles.panel} ${styles.scoreRow}`}>
        <div>
          <p className={styles.panelSub}>3회차 발표 점수 · 예시</p>
          <p className={styles.score}>
            80<span className={styles.scoreMax}>/100</span>
          </p>
        </div>
        <span className={styles.ok}>지난 회차보다 +6점</span>
      </div>
      <div className={styles.panel}>
        <p className={styles.panelTitle}>이번 회차에서 고칠 것</p>
        {FIXES.map((fix, index) => (
          <div
            key={fix.title}
            className={`${styles.row} ${index === FIXES.length - 1 ? styles.rowLast : ''}`}
          >
            <span>
              <strong>{fix.title}</strong>
              <br />
              <span className={styles.rowSub}>{fix.text}</span>
            </span>
            <span className={styles.time}>{fix.time}</span>
          </div>
        ))}
      </div>
    </>
  );
}
