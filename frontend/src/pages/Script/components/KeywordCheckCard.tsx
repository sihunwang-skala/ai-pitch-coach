// pages/Script/components/KeywordCheckCard.tsx — 오른쪽 '키워드 반영' 카드 (피그마 aside.card.keyword-check)
// 꼭 말해야 하는 키워드가 스크립트의 어느 장에 들어 있는지. 없는 것이 위로 오게
// 아래 [빠진 키워드 한 번에 넣기]를 누르면 빠진 키워드마다 차례로 AI 코치에게 넣을 장과 문장을 물어 넣음 (12/4 QA 3번, 인서 님)
// 추천 문장이 없거나 키워드가 빠진 문장이면 틀 문장을 넣음. 묻기와 넣기는 ScriptPage가 함. 이 카드는 진행과 결과만 그림
import { coachDataNotice } from '@/lib/aiDataNotice';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ScriptKeyword } from '@/types/api';
import { countIncluded, getPlaceText, isIncluded, sortMissingFirst } from '../keywordCheck';
import styles from './cards.module.css';

export interface InsertAllProgress {
  done: number; // 넣기를 마친 키워드 수
  total: number; // 넣을 빠진 키워드 수
}

interface KeywordCheckCardProps {
  keywords: ScriptKeyword[];
  hasReport: boolean;
  progress: InsertAllProgress | null; // 한 번에 넣는 중이면 진행
  isBusy: boolean; // 다른 넣기나 AI로 고치기가 가는 중이면 버튼을 끔
  resultMessage: string | null; // 다 넣은 뒤 한 줄
  errorMessage: string | null; // 시작하지 못했을 때 문구
  onInsertAll: () => void; // [빠진 키워드 한 번에 넣기]
}

export function KeywordCheckCard({
  hasReport,
  keywords,
  progress,
  isBusy,
  resultMessage,
  errorMessage,
  onInsertAll,
}: KeywordCheckCardProps) {
  const includedCount = countIncluded(keywords);
  const missingCount = keywords.length - includedCount;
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

      {resultMessage !== null && progress === null && (
        <p className={styles.insertResult} role="status">
          {resultMessage}
        </p>
      )}
      {errorMessage !== null && (
        <p className={shared.error} role="alert">
          {errorMessage}
        </p>
      )}
      {missingCount > 0 && <p className={styles.dataNotice}>{coachDataNotice(hasReport)}</p>}

      <button
        type="button"
        className={styles.insertAllButton}
        disabled={missingCount === 0 || progress !== null || isBusy}
        onClick={onInsertAll}
      >
        {progress !== null ? (
          <>
            <span className={styles.spinner} aria-hidden="true" />
            빠진 키워드 넣는 중… {progress.done}/{progress.total}
          </>
        ) : (
          '빠진 키워드 한 번에 넣기'
        )}
      </button>
    </aside>
  );
}
