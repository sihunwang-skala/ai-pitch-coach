// pages/Script/components/KeywordCheckCard.tsx — 오른쪽 '키워드 반영' 카드 (피그마 aside.card.keyword-check)
// 꼭 말해야 하는 키워드가 스크립트의 어느 장에 들어 있는지. 없는 것이 위로 오게
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ScriptKeyword } from '@/types/api';
import { countIncluded, getPlaceText, isIncluded, sortMissingFirst } from '../keywordCheck';
import styles from './cards.module.css';

interface KeywordCheckCardProps {
  keywords: ScriptKeyword[];
}

export function KeywordCheckCard({ keywords }: KeywordCheckCardProps) {
  const includedCount = countIncluded(keywords);
  // 키워드가 하나도 없으면 '0 / 0'에 색을 넣지 않음 (다 넣은 것처럼 초록으로 보이지 않게)
  const ratioTone =
    keywords.length === 0 ? '' : includedCount === keywords.length ? shared.good : shared.warn;

  return (
    <aside className={`${styles.card} ${styles.check}`}>
      <header className={styles.head}>
        <h2 className={styles.title}>키워드 반영</h2>
        <span className={`${styles.ratio} ${ratioTone}`}>
          {includedCount} / {keywords.length}
        </span>
      </header>

      <ul className={styles.checks}>
        {sortMissingFirst(keywords).map((keyword) => {
          const included = isIncluded(keyword);
          return (
            <li key={keyword.id} className={styles.checkRow}>
              <div className={styles.checkNames}>
                <span className={styles.checkName}>{keyword.text}</span>
                <span className={included ? styles.place : styles.placeMissing}>
                  {getPlaceText(keyword.slideNos)}
                </span>
              </div>
              <span
                className={`${shared.chip} ${included ? shared.good : shared.bad} ${styles.chip}`}
              >
                {included ? '포함' : '없음'}
              </span>
            </li>
          );
        })}
      </ul>

      {/* 넣을 위치 추천 — API가 아직 없어서 꺼 둠 */}
      <button type="button" className={styles.softButton} disabled>
        빠진 키워드 넣을 위치 추천
      </button>
    </aside>
  );
}
