// pages/Script/components/KeywordCheckCard.tsx — 오른쪽 '키워드 반영' 카드 (피그마 aside.card.keyword-check)
// 꼭 말해야 하는 키워드가 스크립트의 어느 장에 들어 있는지. 없는 것이 위로 오게
// [빠진 키워드 넣을 위치 추천]을 누르면 빠진 키워드마다 넣을 장과 [N장에 넣기]가 나옴 → 누르면 그 장 끝에 키워드를 넣고 저장
// ※ 넣을 위치를 추천해 주는 엔진 API가 아직 없어서, 장표 글에 그 키워드가 있는 장 · 없으면 지금 장으로 정함 (keywordCheck.ts)
import { useState } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ScriptKeyword, ScriptSlide } from '@/types/api';
import {
  countIncluded,
  findPlaceSlideNo,
  getPlaceText,
  isIncluded,
  sortMissingFirst,
} from '../keywordCheck';
import styles from './cards.module.css';

interface KeywordCheckCardProps {
  keywords: ScriptKeyword[];
  slides: ScriptSlide[];
  currentNo: number; // 지금 쓰는 장 (넣을 장을 못 찾으면 여기에)
  isInserting: boolean; // 넣는 중이거나 AI가 고치는 중이면 넣기 버튼을 끔
  errorMessage: string | null; // 넣지 못했을 때 문구
  onInsert: (keyword: ScriptKeyword, slideNo: number) => void;
}

export function KeywordCheckCard({
  keywords,
  slides,
  currentNo,
  isInserting,
  errorMessage,
  onInsert,
}: KeywordCheckCardProps) {
  // 넣을 위치를 보여 주는 중인지 (아래 버튼을 누르면 켜짐)
  const [showPlaces, setShowPlaces] = useState(false);
  const includedCount = countIncluded(keywords);
  const hasMissing = includedCount < keywords.length;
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
          const placeNo = findPlaceSlideNo(keyword, slides, currentNo);
          return (
            <li key={keyword.id} className={styles.checkRow}>
              <div className={styles.checkNames}>
                <span className={styles.checkName}>{keyword.text}</span>
                <span className={included ? styles.place : styles.placeMissing}>
                  {getPlaceText(keyword.slideNos)}
                </span>
                {showPlaces && !included && (
                  <button
                    type="button"
                    className={`${styles.tool} ${styles.insertButton}`}
                    disabled={isInserting}
                    onClick={() => onInsert(keyword, placeNo)}
                  >
                    {placeNo}장에 넣기
                  </button>
                )}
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

      {errorMessage !== null && (
        <p className={shared.error} role="alert">
          {errorMessage}
        </p>
      )}

      <button
        type="button"
        className={styles.softButton}
        disabled={!hasMissing}
        aria-pressed={showPlaces}
        onClick={() => setShowPlaces((shown) => !shown)}
      >
        빠진 키워드 넣을 위치 추천
      </button>
    </aside>
  );
}
