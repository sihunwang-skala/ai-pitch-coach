// pages/Documents/components/UploadCard.tsx — '1. 자료 올리기' 카드 (피그마 section.card.uploads)
// 올린 줄: 종류 네모 · 이름과 설명 · 올린 파일과 상태 칩 · ✕(지우기)
// 안 올린 줄: 줄 전체가 점선 칸 — 누르거나 파일을 끌어다 놓으면 올림. 못 올리거나 못 지웠으면 줄 아래에 빨간 문장
import { useRef, useState, type ChangeEvent, type DragEvent, type ReactNode } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { DocumentResponse, DocumentType } from '@/types/api';
import {
  MAX_DOCUMENT_MB,
  UPLOAD_ROWS,
  countUploaded,
  findDocument,
  getFileText,
  getStatusChip,
  type UploadRowMeta,
} from '../documentRows';
import styles from './cards.module.css';
import { CloseIcon, UploadIcon } from './icons';

// 올리거나 지우다 실패한 종류와 서버가 준 문장
export interface RowError {
  type: DocumentType;
  message: string;
}

interface UploadCardProps {
  documents: DocumentResponse[];
  uploadingType: DocumentType | null; // 지금 올리는 중인 종류 (없으면 null)
  busy: boolean; // 올리거나 지우는 중이면 모든 줄의 버튼을 꺼 둠
  rowError: RowError | null;
  onUpload: (type: DocumentType, file: File) => void;
  onDelete: (document: DocumentResponse) => void;
  extraRow?: ReactNode; // 목록 끝에 붙는 줄 (발표 대본 올리기 — 문서 종류가 아니라 개수에는 안 셈)
  rows?: UploadRowMeta[]; // 줄 정보 — 제안 전략에 맞춰 (필수)·(선택)을 붙인 것 (documentRows.uploadRows)
}

export function UploadCard({
  documents,
  uploadingType,
  busy,
  rowError,
  onUpload,
  onDelete,
  extraRow,
  rows = UPLOAD_ROWS,
}: UploadCardProps) {
  return (
    <section className={styles.card}>
      <header className={styles.head}>
        <h2 className={styles.title}>1. 자료 올리기</h2>
        <span className={styles.count}>
          {rows.length}개 중 {countUploaded(documents)}개 올림
        </span>
      </header>
      <ul className={styles.rows}>
        {rows.map((row) => {
          const document = findDocument(documents, row.type);
          const errorMessage =
            rowError !== null && rowError.type === row.type ? rowError.message : null;
          return document === undefined ? (
            <EmptyRow
              key={row.key}
              row={row}
              isUploading={uploadingType === row.type}
              disabled={busy}
              errorMessage={errorMessage}
              onUpload={onUpload}
            />
          ) : (
            <FilledRow
              key={row.key}
              row={row}
              document={document}
              disabled={busy}
              errorMessage={errorMessage}
              onDelete={onDelete}
            />
          );
        })}
        {extraRow}
      </ul>
    </section>
  );
}

interface FilledRowProps {
  row: UploadRowMeta;
  document: DocumentResponse;
  disabled: boolean;
  errorMessage: string | null;
  onDelete: (document: DocumentResponse) => void;
}

// 올린 줄 — 잘못 올렸으면 ✕로 지우고, 지우면 점선 칸으로 바뀌어 다시 올릴 수 있음
function FilledRow({ row, document, disabled, errorMessage, onDelete }: FilledRowProps) {
  const chip = getStatusChip(document.extractStatus);
  return (
    <li className={styles.row}>
      <div className={styles.line}>
        <span className={styles.fileType} aria-hidden="true">
          {row.badge}
        </span>
        <span className={styles.names}>
          <strong className={styles.name}>{row.label}</strong>
          <span className={styles.sub}>{row.hint}</span>
        </span>
        <div className={styles.file}>
          <span className={styles.fileName}>{getFileText(document, row.unit)}</span>
          <span className={`${shared.chip} ${shared[chip.tone]} ${styles.chip}`}>{chip.text}</span>
        </div>
        <button
          type="button"
          className={styles.removeButton}
          aria-label={`${row.label} ${document.fileName} 지우기`}
          disabled={disabled}
          onClick={() => onDelete(document)}
        >
          <CloseIcon />
        </button>
      </div>
      {errorMessage !== null && (
        <p className={shared.error} role="alert">
          {errorMessage}
        </p>
      )}
    </li>
  );
}

interface EmptyRowProps {
  row: UploadRowMeta;
  isUploading: boolean;
  disabled: boolean;
  errorMessage: string | null;
  onUpload: (type: DocumentType, file: File) => void;
}

// 안 올린 줄 — 점선 칸 전체가 버튼. 숨겨 둔 파일 선택 칸을 대신 눌러 주고, 끌어다 놓은 파일도 받음
function EmptyRow({ row, isUploading, disabled, errorMessage, onUpload }: EmptyRowProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragOver, setIsDragOver] = useState(false); // 파일을 끌고 칸 위에 있을 때 점선을 진하게

  // 파일 선택 창에서 파일을 골랐을 때
  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file === undefined) return;
    onUpload(row.type, file);
  }

  function handleDragOver(event: DragEvent<HTMLButtonElement>) {
    event.preventDefault(); // 막지 않으면 브라우저가 파일을 새 탭으로 엶
    if (!disabled) setIsDragOver(true);
  }

  function handleDrop(event: DragEvent<HTMLButtonElement>) {
    event.preventDefault();
    setIsDragOver(false);
    const file = event.dataTransfer.files[0];
    if (disabled || file === undefined) return;
    onUpload(row.type, file);
  }

  return (
    <li className={`${styles.row} ${styles.emptyRow}`}>
      <button
        type="button"
        className={`${styles.slot} ${isDragOver ? styles.dragOver : ''}`}
        aria-label={`${row.label} 올리기`}
        aria-busy={isUploading}
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        onDragOver={handleDragOver}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={handleDrop}
      >
        <svg className={styles.dashFrame} aria-hidden="true">
          <rect />
        </svg>
        <span className={styles.fileType} aria-hidden="true">
          {row.badge}
        </span>
        <span className={styles.names}>
          <strong className={styles.name}>{row.label}</strong>
          <span className={styles.sub}>{row.hint}</span>
          {/* 올릴 수 있는 형식과 크기 — 파일 선택 창에서 안 보이는 파일이 왜 안 보이는지 알 수 있게 */}
          <span className={styles.formats}>
            {row.formats} · {MAX_DOCUMENT_MB[row.type]}MB까지
          </span>
        </span>
        {isUploading ? (
          <span className={styles.slotBusy}>올리는 중…</span>
        ) : (
          <span className={styles.slotIcon} aria-hidden="true">
            <UploadIcon />
          </span>
        )}
      </button>
      <input
        ref={inputRef}
        className={styles.fileInput}
        type="file"
        accept={row.accept}
        aria-label={`${row.label} 파일 고르기`}
        tabIndex={-1}
        onChange={handleChange}
      />
      {errorMessage !== null && (
        <p className={shared.error} role="alert">
          {errorMessage}
        </p>
      )}
    </li>
  );
}
