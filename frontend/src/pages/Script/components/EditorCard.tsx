// pages/Script/components/EditorCard.tsx — 가운데 카드 (피그마 article.card.editor)
// 위: 제목 + 'AI 초안' 칩 / 큰 장표 / 스크립트 입력 칸 + AI로 고치기 / 아래: 키워드 칩 · 저장 상태 · 다음 장
// 장을 바꾸면 ScriptPage가 key를 바꿔 이 카드를 새로 만듦 → 쓰던 글(state)이 그 장의 글로 다시 시작됨
import { useState, type ChangeEvent } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ScriptRewriteMode, ScriptSlide } from '@/types/api';
import { REWRITE_TOOLS, getSaveText, getSlideHeading } from '../scriptSlides';
import styles from './cards.module.css';

interface EditorCardProps {
  slide: ScriptSlide; // 지금 쓰는 장 (저장된 값)
  total: number; // 전체 장 수
  isSaving: boolean;
  isRewriting: boolean; // AI가 고치는 중이면 입력 칸과 버튼을 잠깐 막음
  errorMessage: string | null; // 저장·AI로 고치기에 실패했을 때 서버가 준 문장
  hasNext: boolean; // 다음 장이 있는지 (마지막 장이면 false)
  onSave: (text: string) => void;
  onRewrite: (mode: ScriptRewriteMode, onDone: (text: string) => void) => void; // 끝나면 onDone(고친 글)
  onNext: () => void;
}

export function EditorCard({
  slide,
  total,
  isSaving,
  isRewriting,
  errorMessage,
  hasNext,
  onSave,
  onRewrite,
  onNext,
}: EditorCardProps) {
  const [draft, setDraft] = useState(slide.text);

  function handleChange(event: ChangeEvent<HTMLTextAreaElement>) {
    setDraft(event.target.value);
  }

  // 입력 칸에서 나갈 때 (다른 곳을 누르거나 Tab) 저장 — 저장 버튼이 따로 없음
  function handleBlur() {
    if (draft !== slide.text) onSave(draft);
  }

  // 'AI로 고치기' 버튼을 눌렀을 때
  function handleRewrite(mode: ScriptRewriteMode) {
    onRewrite(mode, (text) => {
      setDraft(text);
      onSave(text);
    });
  }

  return (
    <article className={`${styles.card} ${styles.editor}`}>
      <header className={styles.head}>
        <h2 className={styles.title}>{getSlideHeading(slide)}</h2>
        {slide.aiDraft && (
          <span className={`${shared.chip} ${shared.info} ${styles.chip}`}>AI 초안</span>
        )}
      </header>

      {/* 큰 장표 — 그림을 주는 API가 없어서 제목만 */}
      <section className={styles.stage}>
        <header className={styles.stageHead}>
          <span className={styles.stageIcon} aria-hidden="true" />
          <span className={styles.stageLabel}>PPT 장표</span>
          <span className={styles.stageCount}>
            {slide.slideNo} / {total}장
          </span>
        </header>
        <figure className={styles.preview}>
          <figcaption className={styles.previewTitle}>{slide.title}</figcaption>
        </figure>
      </section>

      <section className={styles.script}>
        <header className={styles.scriptHead}>
          <span className={styles.scriptIcon} aria-hidden="true">
            ✎
          </span>
          <h3 className={styles.scriptTitle}>발표 스크립트</h3>
          <span className={styles.scriptSub}>{slide.slideNo}장에서 말할 내용</span>
          <div className={styles.tools}>
            <span className={styles.toolsLabel}>✦ AI로 고치기</span>
            {REWRITE_TOOLS.map((tool) => (
              <button
                key={tool.mode}
                type="button"
                className={styles.tool}
                disabled={isRewriting || isSaving}
                onClick={() => handleRewrite(tool.mode)}
              >
                {tool.label}
              </button>
            ))}
          </div>
        </header>
        <textarea
          className={styles.textarea}
          value={draft}
          readOnly={isRewriting}
          onChange={handleChange}
          onBlur={handleBlur}
          aria-label={`${slide.slideNo}장에서 말할 내용`}
        />
      </section>

      {errorMessage !== null && (
        <p className={shared.error} role="alert">
          {errorMessage}
        </p>
      )}

      <footer className={styles.meta}>
        <span className={`${shared.chip} ${shared.info} ${styles.chip}`}>
          키워드 {slide.keywordCount}개 포함
        </span>
        <span className={styles.saved}>{getSaveText(isSaving)}</span>
        <button type="button" className={styles.nextButton} disabled={!hasNext} onClick={onNext}>
          다음 장 →
        </button>
      </footer>
    </article>
  );
}
