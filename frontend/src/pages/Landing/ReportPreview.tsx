// pages/Landing/ReportPreview.tsx — 랜딩 처음 화면의 '발표 리포트' 화면 예시 (시안 D)
// 받침대 위 모니터 모양. 스크롤하면 모니터가 아래에서 올라와 서고, 옆의 '고칠 점' 쪽지는 서로 다른 속도로 움직임
// 움직임은 CSS(스크롤에 따라 움직이는 애니메이션)만 씀. 지원하지 않는 브라우저 · 움직임 줄이기 설정에선 선 화면 그대로
// 안의 제안·점수·시각은 모두 가상 예시 (목 데이터의 3회차 리포트와 같은 내용)
import styles from './ReportPreview.module.css';

const FIXES = [
  {
    kind: '핵심 문장',
    time: '03:22',
    title: '핵심 문장은 “음” 없이',
    text: '군말을 쉬는 시간으로 바꾸고 문장을 시작해 보세요.',
  },
  { kind: '군말', time: '00:03', title: '‘음, 어’ 대신 잠깐 쉬기' },
  { kind: '발표 톤', time: '01:36', title: '결론에 힘 싣기' },
];

// 장별 말 빠르기 (막대 높이 %) — 1 · 2 · 11장은 고칠 점이 있는 장
const PACE = [92, 70, 58, 62, 55, 66, 60, 52, 64, 57, 88, 50];
const HOT = new Set([0, 1, 10]);

export function ReportPreview() {
  return (
    <section className={styles.wrap} aria-label="발표 리포트 화면 예시 (가상)">
      <div className={styles.monitor}>
        <div className={styles.screen}>
          <div className={styles.top}>
            <div className={styles.tabs}>
              <span className={styles.proposal}>2026 하반기 신사업 제안 · 발표 11.28</span>
              <span className={styles.tabOn}>발표 리포트</span>
              <span className={styles.tab}>질의응답 리포트</span>
              <span className={styles.tab}>회차 비교</span>
            </div>
            <span className={styles.meta}>3회차 · 11.18 · 예시 화면</span>
          </div>

          <div className={styles.grid}>
            <div className={styles.left}>
              <div className={`${styles.tile} ${styles.scoreTile}`}>
                <div>
                  <p className={styles.label}>이번 발표 점수</p>
                  <p className={styles.score}>
                    80<span className={styles.scoreMax}>/100</span>
                  </p>
                </div>
                <p className={styles.delta}>
                  지난 회차보다
                  <strong className={styles.deltaValue}>+6점</strong>
                </p>
              </div>

              <div className={styles.stats}>
                <div className={styles.tile}>
                  <p className={styles.statValue}>04:48</p>
                  <p className={styles.statLabel}>발표 시간 · 48초 초과</p>
                </div>
                <div className={styles.tile}>
                  <p className={styles.statValue}>2곳</p>
                  <p className={styles.statLabel}>문제 구간</p>
                </div>
                <div className={styles.tile}>
                  <p className={styles.statValue}>3개</p>
                  <p className={styles.statLabel}>이번에 고칠 것</p>
                </div>
              </div>

              <div className={styles.tile}>
                <div className={styles.paceHead}>
                  <p className={styles.paceTitle}>장별 말 빠르기</p>
                  <p className={styles.legend}>
                    <span className={styles.legendDot} aria-hidden="true" /> 고칠 점이 있는 장
                  </p>
                </div>
                <div className={styles.bars} aria-hidden="true">
                  {PACE.map((value, index) => (
                    <span
                      key={index}
                      className={`${styles.bar} ${HOT.has(index) ? styles.barHot : ''}`}
                      style={{ height: `${value}%` }}
                    />
                  ))}
                </div>
                <div className={styles.axis}>
                  <span>1장</span>
                  <span>6장</span>
                  <span>12장</span>
                </div>
              </div>
            </div>

            <div className={styles.fixes}>
              <p className={styles.fixesTitle}>이번 회차에서 먼저 고칠 것</p>
              {FIXES.map((fix, index) => (
                <div key={fix.title} className={styles.fix}>
                  <span className={index === 0 ? styles.fixKindHot : styles.fixKind}>
                    {fix.kind} · {fix.time}
                  </span>
                  <strong className={index === 0 ? styles.fixTitleBig : styles.fixTitle}>
                    {fix.title}
                  </strong>
                  {fix.text && <span className={styles.fixText}>{fix.text}</span>}
                </div>
              ))}
              <span className={styles.fakeButton}>다시 연습하기</span>
            </div>
          </div>

          <div className={`${styles.note} ${styles.noteDark}`} aria-hidden="true">
            <span className={styles.noteKindOnDark}>00:10 · 고칠 점</span>
            <strong>1장 · 말이 빨라요</strong>
            <span className={styles.noteTextOnDark}>약 369음절/분, 평소 302</span>
          </div>
          <div className={`${styles.note} ${styles.noteLight}`} aria-hidden="true">
            <span className={styles.noteKind}>00:20 · 고칠 점</span>
            <strong>2장 · 아래쪽을 4.8초 봤어요</strong>
            <span className={styles.noteText}>청중 쪽을 보며 말해 보세요</span>
          </div>
        </div>
      </div>
      <span className={styles.stand} aria-hidden="true" />
    </section>
  );
}
