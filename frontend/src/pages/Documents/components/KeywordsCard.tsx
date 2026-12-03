// pages/Documents/components/KeywordsCard.tsx — '2. 핵심 키워드 정리' 카드 (피그마 section.card.keywords)
// 위: 입력 칸 · 추가 · ✦ AI 추천(추천 줄이 있으면 ✦ 다시 추천) / 아래: 키워드 줄들 (칩 · 글 · ✕). 줄이 많으면 목록 안에서만 스크롤
import { useState, type FormEvent } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { KeyMessage } from '@/types/api';
import {
  MAX_KEYWORD_LENGTH,
  MAX_KEYWORDS,
  getSourceChip,
  hasNoRoomForSuggestions,
  type KeywordList,
} from '../keywordList';
import styles from './cards.module.css';
import { CloseIcon } from './icons';

interface KeywordsCardProps {
  keywords: KeyMessage[];
  listState: KeywordList['state']; // 서버 목록을 읽었는지 — ready가 아니면 추천·추가·지우기를 막음
  isReloading: boolean; // 목록을 다시 받는 중
  onReload: () => void; // 목록을 못 받았을 때 '다시 불러오기'
  isSaving: boolean; // 저장하는 중이면 추가·지우기를 잠깐 막음
  isDrafting: boolean; // AI 추천을 받는 중 (오래 걸릴 수 있음)
  errorMessage: string | null; // 추천·저장에 실패했을 때 서버가 준 문장
  onAdd: (text: string) => void;
  onRemove: (id: number) => void;
  onDraft: () => void; // AI가 자료에서 키워드를 뽑아 새 추천 줄을 맨 아래에 덧붙임
}

export function KeywordsCard({
  keywords,
  listState,
  isReloading,
  onReload,
  isSaving,
  isDrafting,
  errorMessage,
  onAdd,
  onRemove,
  onDraft,
}: KeywordsCardProps) {
  const [text, setText] = useState(''); // 입력 칸에 쓰고 있는 글
  const isFull = keywords.length >= MAX_KEYWORDS; // 다 찼으면 더 추가할 수 없음
  const isLocked = listState !== 'ready' || isSaving; // 목록을 읽기 전·실패·저장 중이면 고치지 못함
  // 추천 줄이 이미 있으면 '다시 추천' — 다시 눌러도 지금 줄(직접 추가·추천 모두)은 그대로, 새 추천만 덧붙음
  const hasSuggestions = keywords.some((keyword) => keyword.source === 'AUTO');
  const draftText = isDrafting ? '✦ 만드는 중…' : hasSuggestions ? '✦ 다시 추천' : '✦ AI 추천';
  // 다 찼으면 추천이 들어갈 자리가 없어서 끔 (추가 버튼처럼, #146 승민 님)
  const noRoom = hasNoRoomForSuggestions(keywords);

  // Enter를 누르거나 추가 버튼을 눌렀을 때
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); // 화면이 새로고침되지 않게
    const trimmed = text.trim();
    if (trimmed === '' || isFull || isLocked) return;
    onAdd(trimmed);
    setText('');
  }

  return (
    <section className={`${styles.card} ${styles.loose}`}>
      <header className={styles.head}>
        <h2 className={styles.title}>2. 핵심 키워드 정리</h2>
      </header>

      <form className={styles.keywordForm} onSubmit={handleSubmit}>
        <input
          className={styles.keywordInput}
          type="text"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="핵심 키워드를 짧은 문장으로 입력하고 Enter를 누르세요 (예: 전담 PM 배정으로 일정 관리)"
          aria-label="핵심 키워드"
          maxLength={MAX_KEYWORD_LENGTH}
        />
        <button type="submit" className={styles.addButton} disabled={isLocked || isFull}>
          추가
        </button>
        <button
          type="button"
          className={styles.draftButton}
          disabled={isLocked || isDrafting || noRoom}
          aria-busy={isDrafting}
          onClick={onDraft}
        >
          {draftText}
        </button>
      </form>

      {listState === 'failed' && (
        <div className={styles.keywordLoadFailed} role="alert">
          <p className={shared.error}>핵심 키워드를 불러오지 못했어요.</p>
          <button
            type="button"
            className={`${shared.outline} ${shared.small}`}
            disabled={isReloading}
            aria-busy={isReloading}
            onClick={onReload}
          >
            다시 불러오기
          </button>
        </div>
      )}

      {errorMessage !== null && (
        <p className={shared.error} role="alert">
          {errorMessage}
        </p>
      )}

      <ul className={styles.keywords}>
        {keywords.map((keyword) => {
          const chip = getSourceChip(keyword.source);
          return (
            <li key={keyword.id} className={styles.keyword}>
              <span className={`${styles.sourceChip} ${styles[chip.tone]}`}>{chip.text}</span>
              <span className={styles.keywordText}>{keyword.text}</span>
              <button
                type="button"
                className={styles.removeButton}
                aria-label={`${keyword.text} 지우기`}
                disabled={isLocked}
                onClick={() => onRemove(keyword.id)}
              >
                <CloseIcon />
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
