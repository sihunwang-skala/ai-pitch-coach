// pages/Documents/components/UploadCard.tsx — '1. 자료 올리기' 카드 (피그마 section.card.uploads)
// 줄마다: 종류 네모 · 이름과 설명 · 올린 파일과 상태 칩 · 올리기/바꾸기 버튼. 못 올렸으면 줄 아래에 빨간 문장
import { useRef, type ChangeEvent } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { DocumentResponse, DocumentType } from '@/types/api';
import {
  UPLOAD_ROWS,
  countUploaded,
  findDocument,
  getButtonText,
  getFileText,
  getStatusChip,
  type UploadRowMeta,
} from '../documentRows';
import styles from './cards.module.css';

// 올리다 실패한 종류와 서버가 준 문장
export interface UploadError {
  type: DocumentType;
  message: string;
}

interface UploadCardProps {
  documents: DocumentResponse[];
  uploadingType: DocumentType | null; // 지금 올리는 중인 종류 (없으면 null)
  uploadError: UploadError | null;
  onUpload: (type: DocumentType, file: File) => void;
}

export function UploadCard({ documents, uploadingType, uploadError, onUpload }: UploadCardProps) {
  return (
    <section className={styles.card}>
      <header className={styles.head}>
        <h2 className={styles.title}>1. 자료 올리기</h2>
        <span className={styles.count}>
          {UPLOAD_ROWS.length}개 중 {countUploaded(documents)}개 올림
        </span>
      </header>
      <ul className={styles.rows}>
        {UPLOAD_ROWS.map((row) => (
          <UploadRow
            key={row.key}
            row={row}
            document={findDocument(documents, row.type)}
            isUploading={row.type !== null && uploadingType === row.type}
            disabled={uploadingType !== null} // 하나를 올리는 동안에는 모든 줄의 버튼을 꺼 둠
            errorMessage={
              uploadError !== null && uploadError.type === row.type ? uploadError.message : null
            }
            onUpload={onUpload}
          />
        ))}
      </ul>
    </section>
  );
}

interface UploadRowProps {
  row: UploadRowMeta;
  document: DocumentResponse | undefined; // 아직 안 올렸으면 undefined
  isUploading: boolean;
  disabled: boolean;
  errorMessage: string | null;
  onUpload: (type: DocumentType, file: File) => void;
}

function UploadRow({
  row,
  document,
  isUploading,
  disabled,
  errorMessage,
  onUpload,
}: UploadRowProps) {
  const inputRef = useRef<HTMLInputElement>(null); // 숨겨 둔 파일 선택 칸 (버튼을 누르면 대신 눌러 줌)
  const chip = document === undefined ? null : getStatusChip(document.extractStatus);
  const canUpload = row.type !== null; // 서버에 종류가 없는 줄은 올릴 수 없음

  // 파일 선택 창에서 파일을 골랐을 때
  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file === undefined || row.type === null) return;
    onUpload(row.type, file);
  }

  return (
    <li className={styles.row}>
      <div className={styles.line}>
        <span className={styles.fileType} aria-hidden="true">
          {row.badge}
        </span>
        <div className={styles.names}>
          <strong className={styles.name}>{row.label}</strong>
          <span className={styles.sub}>{row.hint}</span>
        </div>
        {document !== undefined && chip !== null && (
          <div className={styles.file}>
            <span className={styles.fileName}>{getFileText(document, row.unit)}</span>
            <span className={`${shared.chip} ${shared[chip.tone]} ${styles.chip}`}>
              {chip.text}
            </span>
          </div>
        )}
        <input
          ref={inputRef}
          className={styles.fileInput}
          type="file"
          accept={row.accept}
          aria-label={`${row.label} 파일 고르기`}
          tabIndex={-1}
          onChange={handleChange}
        />
        <button
          type="button"
          className={styles.rowButton}
          disabled={disabled || !canUpload}
          onClick={() => inputRef.current?.click()}
        >
          {getButtonText(isUploading, document !== undefined)}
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
