// pages/Documents/components/DocumentsSkeleton.tsx — 자료 목록을 받는 동안의 회색 자리 (발표 리포트 '불러오는 중'과 같은 방식)
// 카드 네 개(자료 올리기 · 핵심 키워드 · 발표 조건 · 다음 단계)를 같은 자리 · 같은 크기로 두고, 글 대신 회색 막대를 넣음
// 다 받으면 그 자리에 진짜 카드가 들어와 화면이 안 흔들림. 막대의 색과 움직임은 styles/skeleton.module.css
import skeleton from '@/styles/skeleton.module.css';
import page from '../DocumentsPage.module.css';
import { UPLOAD_ROWS } from '../documentRows';
import cards from './cards.module.css';
import styles from './DocumentsSkeleton.module.css';

const KEYWORD_WIDTHS = ['62%', '48%', '70%', '40%']; // 키워드 줄마다 글 길이가 달라 보이게

export function DocumentsSkeleton() {
  return (
    // 회색 자리는 읽어 줄 글이 없어서 상태만 따로 알림
    <div className={page.row} role="status" aria-label="자료를 불러오고 있어요">
      <div className={page.main} aria-hidden="true">
        {/* 1. 자료 올리기: 제목 · 오른쪽 개수 / 줄마다 왼쪽 네모 · 이름과 설명 두 줄 · 오른쪽 칩 */}
        <section className={cards.card}>
          <div className={cards.head}>
            <span className={`${skeleton.bone} ${styles.title}`} />
            <span className={`${skeleton.bone} ${styles.count}`} />
          </div>
          <ul className={cards.rows}>
            {UPLOAD_ROWS.map((row) => (
              <li key={row.key} className={cards.row}>
                <div className={cards.line}>
                  <span className={`${skeleton.bone} ${styles.fileType}`} />
                  <span className={cards.names}>
                    <span className={`${skeleton.bone} ${styles.name}`} />
                    <span className={`${skeleton.bone} ${styles.hint}`} />
                  </span>
                  <span className={`${skeleton.bone} ${styles.chip}`} />
                </div>
              </li>
            ))}
          </ul>
        </section>

        {/* 2. 핵심 키워드 정리: 제목 / 입력 줄 / 키워드 줄들 */}
        <section className={`${cards.card} ${cards.loose}`}>
          <div className={cards.head}>
            <span className={`${skeleton.bone} ${styles.title}`} />
          </div>
          <span className={`${skeleton.bone} ${styles.form}`} />
          <div className={styles.keywords}>
            {KEYWORD_WIDTHS.map((width, key) => (
              <div key={key} className={cards.keyword}>
                <span className={`${skeleton.bone} ${styles.sourceChip}`} />
                <span className={`${skeleton.bone} ${styles.keywordText}`} style={{ width }} />
              </div>
            ))}
          </div>
        </section>
      </div>

      <div className={page.side} aria-hidden="true">
        {/* 3. 발표 조건: 제목 / 값 두 칸 (칸 바탕은 진짜와 같고 글만 회색) */}
        <section className={`${cards.card} ${cards.loose}`}>
          <div className={cards.head}>
            <span className={`${skeleton.bone} ${styles.title}`} />
          </div>
          <div className={cards.stats}>
            {[0, 1].map((key) => (
              <div key={key} className={cards.stat}>
                <span className={`${skeleton.bone} ${styles.statLabel}`} />
                <span className={`${skeleton.bone} ${styles.statValue}`} />
              </div>
            ))}
          </div>
        </section>

        {/* 다음 단계: 작은 제목 · 큰 제목 / 버튼 둘 */}
        <section className={`${cards.card} ${cards.next}`}>
          <span className={`${skeleton.bone} ${styles.eyebrow}`} />
          <span className={`${skeleton.bone} ${styles.nextTitle}`} />
          <span className={`${skeleton.bone} ${styles.button}`} />
          <span className={`${skeleton.bone} ${styles.button}`} />
        </section>
      </div>
    </div>
  );
}
