// pages/Script/components/KeywordCheckCard.tsx — 오른쪽 '키워드 반영' 카드 (피그마 aside.card.keyword-check)
// 꼭 말해야 하는 키워드가 스크립트의 어느 장에 들어 있는지. 없는 것이 위로 오게
// [빠진 키워드 넣을 위치 추천]을 누르면 빠진 키워드마다 [넣을 문장 추천]이 나옴 → AI 코치에게 장과 문장을 물음
// 추천이 오면 'N장 · 문장'과 [넣기] (AI 코치 [스크립트에 넣기]와 같은 길). 추천이 없거나 실패하면, 또 추천 문장에 키워드가 없으면
// 키워드 글자만 넣는 [N장에 키워드만 넣기]
// 묻기와 넣기는 ScriptPage가 함. 이 카드는 받은 상태(advice)를 그리기만 함
import { useState } from 'react';
import { coachDataNotice, scriptDataNotice } from '@/lib/aiDataNotice';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { CoachSuggestion, ScriptKeyword, ScriptSlide } from '@/types/api';
import {
  countIncluded,
  findPlaceSlideNo,
  getPlaceText,
  isIncluded,
  keywordSentence,
  sortMissingFirst,
  suggestionHasKeyword,
  type KeywordAdvice,
} from '../keywordCheck';
import styles from './cards.module.css';

interface KeywordCheckCardProps {
  keywords: ScriptKeyword[];
  slides: ScriptSlide[];
  currentNo: number; // 지금 쓰는 장 (추천을 못 받았을 때 넣을 장을 못 찾으면 여기에)
  hasReport: boolean;
  advice: KeywordAdvice | null; // 마지막으로 물은 키워드의 추천 상태
  isBusy: boolean; // 넣는 중이거나 AI가 고치는 중이면 넣기 버튼을 끔
  errorMessage: string | null; // 넣지 못했을 때 문구
  onAsk: (keyword: ScriptKeyword) => void; // [넣을 문장 추천]
  // [넣기] · [N장에 키워드만 넣기]. polish = 틀 문장이라 넣은 뒤 다듬어 달라고 알릴지
  onInsert: (suggestion: CoachSuggestion, polish: boolean) => void;
}

export function KeywordCheckCard({
  hasReport,
  keywords,
  slides,
  currentNo,
  advice,
  isBusy,
  errorMessage,
  onAsk,
  onInsert,
}: KeywordCheckCardProps) {
  // 넣을 문장 추천 버튼을 보여 주는 중인지 (아래 버튼을 누르면 켜짐)
  const [showPlaces, setShowPlaces] = useState(false);
  const includedCount = countIncluded(keywords);
  const hasMissing = includedCount < keywords.length;
  const isAsking = advice?.status === 'asking'; // 한 번에 한 키워드만 물음
  // 키워드가 하나도 없으면 '0 / 0'에 색을 넣지 않음 (다 넣은 것처럼 초록으로 보이지 않게)
  const ratioTone =
    keywords.length === 0 ? '' : includedCount === keywords.length ? shared.good : shared.warn;

  // 빠진 키워드 한 줄 아래의 추천 칸
  function renderAdvice(keyword: ScriptKeyword) {
    const mine = advice?.keywordId === keyword.id ? advice : null;
    if (mine === null || mine.status === 'asking') {
      return (
        <button
          type="button"
          className={`${styles.tool} ${styles.insertButton}`}
          disabled={isAsking || isBusy}
          onClick={() => onAsk(keyword)}
        >
          {mine === null ? '넣을 문장 추천' : '추천 받는 중…'}
        </button>
      );
    }
    // 추천이 없거나 실패했을 때 · 추천 문장에 키워드가 없을 때 쓰는 길: 키워드로 만든 틀 문장을 장 끝에 넣음
    const placeNo = findPlaceSlideNo(keyword, slides, currentNo);
    const keywordOnly = (
      <button
        type="button"
        className={`${styles.tool} ${styles.insertButton}`}
        disabled={isBusy}
        onClick={() =>
          onInsert(
            { slideNo: placeNo, text: keywordSentence(keyword.text), after: null, seconds: 0 },
            true,
          )
        }
      >
        {placeNo}장에 키워드만 넣기
      </button>
    );
    if (mine.status === 'found') {
      const { suggestion } = mine;
      const hasKeyword = suggestionHasKeyword(suggestion, keyword.text);
      return (
        <div className={styles.advice}>
          <p className={styles.adviceText}>
            <span className={styles.adviceSlide}>{suggestion.slideNo}장</span> · {suggestion.text}
          </p>
          {!hasKeyword && (
            <p className={styles.adviceNote}>
              추천 문장에 키워드가 없어요. 키워드만 넣을 수도 있어요.
            </p>
          )}
          <div className={styles.adviceButtons}>
            <button
              type="button"
              className={`${styles.tool} ${styles.insertButton}`}
              disabled={isBusy}
              onClick={() => onInsert(suggestion, false)}
            >
              넣기
            </button>
            {!hasKeyword && keywordOnly}
          </div>
        </div>
      );
    }
    return (
      <div className={styles.advice}>
        <p className={styles.adviceNote}>{mine.message}</p>
        {keywordOnly}
      </div>
    );
  }

  return (
    <aside className={`${styles.card} ${styles.check}`}>
      <header className={styles.head}>
        <h2 className={styles.title}>키워드 반영</h2>
        <span className={`${styles.ratio} ${ratioTone}`}>
          {includedCount} / {keywords.length}
        </span>
      </header>

      {showPlaces && hasMissing && (
        <p className={styles.dataNotice}>
          {coachDataNotice(hasReport)} ‘키워드만 넣기’로 다듬을 때는 {scriptDataNotice}
        </p>
      )}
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
                {showPlaces && !included && renderAdvice(keyword)}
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
