// pages/Script/components/EditorCard.tsx — 가운데 카드 (피그마 article.card.editor)
// 위: 제목 + 'AI 초안' 칩 / 큰 장표 / 스크립트 입력 칸 + AI로 고치기 / 아래: 키워드 칩 · 저장 상태 · 다음 장
// 장을 바꾸면 ScriptPage가 key를 바꿔 이 카드를 새로 만듦 → 쓰던 글(state)이 그 장의 글로 다시 시작됨
import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ScriptRewriteMode, ScriptSlide } from '@/types/api';
import { caretAfter } from '../keywordCheck';
import { REWRITE_TOOLS, getSaveText, getSlideHeading } from '../scriptSlides';
import styles from './cards.module.css';
import { SlideImage } from './SlideImage';

// 키워드 반영 카드에서 방금 이 장에 넣은 문장 (ScriptPage가 넣은 장일 때만 넘김)
export interface InsertedText {
  slideNo: number;
  text: string; // 넣은 문장
  polish: boolean; // 틀 문장이라 '다듬어 주세요'를 보여 줄지
  id: number; // 넣을 때마다 새 값 → 다시 커서를 옮김
}

interface EditorCardProps {
  slide: ScriptSlide; // 지금 쓰는 장 (저장된 값)
  total: number; // 전체 장 수
  isSaving: boolean;
  isSaveFailed: boolean; // 이 장의 마지막 저장이 실패했는지
  isRewriting: boolean; // AI가 고치는 중이면 입력 칸과 버튼을 잠깐 막음
  isInserting: boolean; // 키워드·코치 문장을 넣는 중이면 'AI로 고치기'를 끔 (넣기 전 글을 고쳐 넣은 문장을 덮지 않게, #257 은주 님 1)
  errorMessage: string | null; // 저장·AI로 고치기에 실패했을 때 서버가 준 문장
  hasNext: boolean; // 다음 장이 있는지 (마지막 장이면 false)
  onSave: (text: string) => void;
  // 지금 쓴 글(draft)을 넘김 → 저장 안 된 글이면 먼저 저장하고 고침. 고친 글을 돌려주고, 실패하면 null
  onRewrite: (mode: ScriptRewriteMode, draft: string) => Promise<string | null>;
  onNext: () => void;
  onImageError: () => void; // 장표 그림을 못 불러옴 (주소 만료 등)
  inserted: InsertedText | null; // 방금 이 장에 넣은 문장. 넣은 문장 끝에 커서를 둠
}

export function EditorCard({
  slide,
  total,
  isSaving,
  isSaveFailed,
  isRewriting,
  isInserting,
  errorMessage,
  hasNext,
  onSave,
  onRewrite,
  onNext,
  onImageError,
  inserted,
}: EditorCardProps) {
  const [draft, setDraft] = useState(slide.text);
  // AI가 고치기 바로 전의 글. null이 아니면 '되돌리기' 버튼을 보여 줌
  const [undoText, setUndoText] = useState<string | null>(null);
  // 저장된 글이 이 칸 밖에서 바뀌면(AI 코치의 [스크립트에 넣기]) 따라감 — 손대지 않은 글일 때만
  // 쓰던 글이 있으면 그대로 둠 (ScriptPage가 넣기 전에 쓰던 글을 먼저 저장해서, 보통은 손대지 않은 상태로 옴)
  const [savedText, setSavedText] = useState(slide.text);
  if (slide.text !== savedText) {
    setSavedText(slide.text);
    if (draft === savedText) {
      setDraft(slide.text);
      setUndoText(null);
    }
  }
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // 키워드 반영 카드에서 넣으면 입력 칸에 들어가 넣은 문장 끝에 커서를 둠 → 바로 이어서 다듬을 수 있게
  // 넣은 글은 이 카드가 그 장의 글로 따라간 뒤(그림을 그린 뒤)라 칸의 지금 글에서 자리를 셈
  const insertedId = inserted?.id ?? null;
  const insertedText = inserted?.text ?? '';
  useEffect(() => {
    const textarea = textareaRef.current;
    if (insertedId === null || textarea === null) return;
    const caret = caretAfter(textarea.value, insertedText);
    textarea.focus();
    textarea.setSelectionRange(caret, caret);
  }, [insertedId, insertedText]);
  // '다듬어 주세요' 한 줄 — 틀 문장을 넣었을 때만. 글을 고치기 시작하면 숨김
  const [polishedId, setPolishedId] = useState<number | null>(null);
  const showPolish = inserted !== null && inserted.polish && polishedId !== inserted.id;

  function handleChange(event: ChangeEvent<HTMLTextAreaElement>) {
    setDraft(event.target.value);
    setUndoText(null); // 고친 글을 손보기 시작하면 되돌리기는 없앰
    if (inserted !== null) setPolishedId(inserted.id); // 다듬기 시작했으니 안내를 숨김
  }

  // 입력 칸에서 나갈 때 (다른 곳을 누르거나 Tab) 저장 — 저장 버튼이 따로 없음
  function handleBlur() {
    if (isRewriting) return; // 고치는 중에는 ScriptPage가 저장까지 맡음
    if (draft !== slide.text) onSave(draft);
  }

  // 'AI로 고치기' 버튼을 눌렀을 때 — 고친 글은 입력 칸에만 넣고, 저장은 평소처럼 칸에서 나갈 때
  async function handleRewrite(mode: ScriptRewriteMode) {
    const before = draft;
    const text = await onRewrite(mode, before);
    if (text === null || text === before) return; // 실패했거나 바뀐 것이 없음
    setUndoText(before);
    setDraft(text);
    textareaRef.current?.focus(); // 칸에 들어가 있어야 나갈 때 저장됨
  }

  // '되돌리기' — 고치기 전의 글로 돌리고 그 글을 저장 (고친 글이 이미 저장됐을 수 있어서 늘 저장)
  function handleUndo() {
    if (undoText === null) return;
    setDraft(undoText);
    setUndoText(null);
    onSave(undoText);
  }

  return (
    <article className={`${styles.card} ${styles.editor}`}>
      <header className={styles.head}>
        <h2 className={styles.title}>{getSlideHeading(slide)}</h2>
        {slide.aiDraft && (
          <span className={`${shared.chip} ${shared.info} ${styles.chip}`}>AI 초안</span>
        )}
      </header>

      {/* 큰 장표 — 서버가 만든 그림. 없으면(만드는 중·못 만듦) 제목만 */}
      <section className={styles.stage}>
        <header className={styles.stageHead}>
          <span className={styles.stageIcon} aria-hidden="true" />
          <span className={styles.stageLabel}>PPT 장표</span>
          <span className={styles.stageCount}>
            {slide.slideNo} / {total}장
          </span>
        </header>
        <figure className={styles.preview}>
          <SlideImage
            imageUrl={slide.imageUrl}
            alt={getSlideHeading(slide)}
            onLoadError={onImageError}
          >
            <figcaption className={styles.previewTitle}>{slide.title}</figcaption>
          </SlideImage>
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
                disabled={isRewriting || isInserting}
                onClick={() => handleRewrite(tool.mode)}
              >
                {tool.label}
              </button>
            ))}
            {undoText !== null && (
              <button
                type="button"
                className={styles.tool}
                disabled={isRewriting || isInserting}
                onMouseDown={(event) => event.preventDefault()} // 입력 칸에서 나가지 않게 (나가면 고친 글이 먼저 저장됨)
                onClick={handleUndo}
              >
                되돌리기
              </button>
            )}
          </div>
        </header>
        <textarea
          ref={textareaRef}
          className={styles.textarea}
          value={draft}
          readOnly={isRewriting}
          onChange={handleChange}
          onBlur={handleBlur}
          aria-label={`${slide.slideNo}장에서 말할 내용`}
        />
        {showPolish && (
          <p className={styles.polishHint} role="status">
            넣은 문장을 발표에 맞게 다듬어 주세요
          </p>
        )}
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
        <span className={styles.saved}>
          {getSaveText(isSaving, isSaveFailed, draft !== slide.text)}
        </span>
        <button
          type="button"
          className={styles.nextButton}
          disabled={!hasNext || isRewriting}
          onClick={onNext}
        >
          다음 장 →
        </button>
      </footer>
    </article>
  );
}
