// pages/Script/components/ScriptLoading.tsx — 발표 스크립트를 받는 동안 보여 줄 회색 자리
// 도는 표시 대신 화면 배치(왼쪽 장표 · 가운데 큰 장표와 스크립트 · 오른쪽 키워드 반영과 AI 코치)를 회색 막대로 그려 둠
// 받고 나면 같은 자리에 카드가 들어와서 화면이 덜 흔들림 (발표 리포트의 ReportSkeleton과 같은 방식)
// 회색 막대의 색과 움직임은 styles/skeleton.module.css. 카드 틀은 실제 카드와 같은 cards.module.css를 씀
import skeleton from '@/styles/skeleton.module.css';
import page from '../ScriptPage.module.css';
import cards from './cards.module.css';
import styles from './ScriptLoading.module.css';

const THUMB_COUNT = 5; // 왼쪽 작은 장표 수
const KEYWORD_COUNT = 5; // 키워드 반영 줄 수
const SCRIPT_LINES = ['92%', '84%', '96%', '60%']; // 스크립트 칸 안 글 줄의 너비
const COACH_LINES = ['86%', '64%']; // AI 코치 첫 말 줄의 너비

export function ScriptLoading() {
  return (
    // 회색 자리는 읽어 줄 글이 없어서 상태만 따로 알림
    <div role="status" aria-label="발표 스크립트를 불러오는 중이에요">
      <div className={page.row} aria-hidden="true">
        {/* 왼쪽: 장표 — 제목 줄 + 번호와 작은 장표 */}
        <div className={`${cards.card} ${cards.slides}`}>
          <div className={cards.head}>
            <span className={`${skeleton.bone} ${styles.boneTitle}`} />
            <span className={`${skeleton.bone} ${styles.boneSub}`} />
          </div>
          <div className={styles.thumbs}>
            {Array.from({ length: THUMB_COUNT }, (_, key) => (
              <div key={key} className={styles.thumb}>
                <span className={`${skeleton.bone} ${styles.boneNo}`} />
                <span className={`${skeleton.bone} ${styles.boneThumb}`} />
              </div>
            ))}
          </div>
        </div>

        {/* 가운데: 제목 줄 → 큰 장표 → 스크립트 제목 줄과 입력 칸 → 아래 줄 */}
        <div className={`${cards.card} ${cards.editor}`}>
          <div className={cards.head}>
            <span className={`${skeleton.bone} ${styles.boneHeading}`} />
            <span className={`${skeleton.bone} ${styles.boneChip}`} />
          </div>
          <span className={`${skeleton.bone} ${styles.bonePreview}`} />
          <div className={cards.head}>
            <span className={`${skeleton.bone} ${styles.boneScriptTitle}`} />
            <span className={`${skeleton.bone} ${styles.boneTools}`} />
          </div>
          <div className={styles.textBox}>
            {SCRIPT_LINES.map((width, key) => (
              <span key={key} className={`${skeleton.bone} ${styles.boneLine}`} style={{ width }} />
            ))}
          </div>
          <div className={cards.head}>
            <span className={`${skeleton.bone} ${styles.boneChip}`} />
            <span className={`${skeleton.bone} ${styles.boneSaved}`} />
            <span className={`${skeleton.bone} ${styles.boneButton}`} />
          </div>
        </div>

        {/* 오른쪽: 키워드 반영(줄마다 이름 · 장 · 칩 + 아래 버튼) → AI 코치 */}
        <div className={page.side}>
          <div className={`${cards.card} ${cards.check}`}>
            <div className={cards.head}>
              <span className={`${skeleton.bone} ${styles.boneTitle}`} />
              <span className={`${skeleton.bone} ${styles.boneRatio}`} />
            </div>
            {Array.from({ length: KEYWORD_COUNT }, (_, key) => (
              <div key={key} className={styles.keywordRow}>
                <div className={styles.keywordNames}>
                  <span className={`${skeleton.bone} ${styles.boneKeyword}`} />
                  <span className={`${skeleton.bone} ${styles.bonePlace}`} />
                </div>
                <span className={`${skeleton.bone} ${styles.boneChip}`} />
              </div>
            ))}
            <span className={`${skeleton.bone} ${styles.boneWide}`} />
          </div>
          <div className={`${cards.card} ${styles.coach}`}>
            <span className={`${skeleton.bone} ${styles.boneTitle}`} />
            {COACH_LINES.map((width, key) => (
              <span key={key} className={`${skeleton.bone} ${styles.boneLine}`} style={{ width }} />
            ))}
            <span className={`${skeleton.bone} ${styles.boneInput}`} />
          </div>
        </div>
      </div>
    </div>
  );
}
