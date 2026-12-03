// pages/Qa/components/QaStartSkeleton.tsx — 질의응답 연습 시작 전 화면을 준비하는 동안의 회색 자리 (발표 리포트 '불러오는 중'과 같은 방식)
// 카드 두 개(진행 방법 · 내가 추가한 질문)와 맨 아래 버튼을 같은 자리 · 같은 크기로 두고, 글 대신 회색 막대를 넣음
// 막대의 색과 움직임은 styles/skeleton.module.css
import skeleton from '@/styles/skeleton.module.css';
import page from '../QaStartPage.module.css';
import styles from './QaStartSkeleton.module.css';

const QUESTION_WIDTHS = ['72%', '58%', '66%']; // 질문 줄마다 글 길이가 달라 보이게

// 회차 목록을 받는 동안 (잠겼는지 아직 모름) — 시작 전 화면 전체
export function QaStartSkeleton() {
  return (
    // 회색 자리는 읽어 줄 글이 없어서 상태만 따로 알림
    <div className={page.page} role="status" aria-label="질의응답 연습을 준비하고 있어요">
      {/* 진행 방법: 제목 · 안내 / 번호 칸 셋 / 아래 한 줄 */}
      <section className={page.card} aria-hidden="true">
        <div className={page.head}>
          <span className={`${skeleton.bone} ${styles.title}`} />
          <span className={`${skeleton.bone} ${styles.sub}`} />
        </div>
        <div className={page.steps}>
          {[0, 1, 2].map((key) => (
            <div key={key} className={page.step}>
              <span className={`${skeleton.bone} ${styles.stepNo}`} />
              <span className={page.stepBody}>
                <span className={`${skeleton.bone} ${styles.stepTitle}`} />
                <span className={`${skeleton.bone} ${styles.stepText}`} />
              </span>
            </div>
          ))}
        </div>
        <span className={`${skeleton.bone} ${styles.note}`} />
      </section>

      {/* 내가 추가한 질문: 제목 · 안내 / 입력 줄 / 목록 */}
      <section className={page.card} aria-hidden="true">
        <div className={page.head}>
          <span className={`${skeleton.bone} ${styles.titleShort}`} />
          <span className={`${skeleton.bone} ${styles.sub}`} />
        </div>
        <span className={`${skeleton.bone} ${styles.addForm}`} />
        <div className={page.list}>
          <div className={page.listHead}>
            <span className={`${skeleton.bone} ${styles.listHead}`} />
          </div>
          <QuestionRowsSkeleton />
        </div>
      </section>

      {/* 연습하러 가기 */}
      <div className={page.cta} aria-hidden="true">
        <span className={`${skeleton.bone} ${styles.go}`} />
      </div>
    </div>
  );
}

// 내가 추가한 질문을 받는 동안 — 질문 줄 자리 (시작 전 화면 안에서도 따로 씀)
export function QuestionRowsSkeleton() {
  return (
    <ul className={page.rows} aria-hidden="true">
      {QUESTION_WIDTHS.map((width, key) => (
        <li key={key} className={page.row}>
          <span className={styles.question}>
            <span className={`${skeleton.bone} ${styles.questionText}`} style={{ width }} />
          </span>
          <span className={`${skeleton.bone} ${styles.icons}`} />
        </li>
      ))}
    </ul>
  );
}
