// pages/Overview/components/DocumentUploadRow.tsx — 문서 한 종류를 올리거나 바꾸는 행 (누르면 파일 선택 창)
import type { ChangeEvent } from 'react';
import type { DocumentResponse, DocumentType } from '@/types/api';
import { DOCUMENT_META, formatPageCount } from '../documentMeta';
import styles from './DocumentUploadRow.module.css';

interface DocumentUploadRowProps {
  type: DocumentType;
  document: DocumentResponse | undefined; // 아직 안 올렸으면 undefined
  isUploading: boolean; // 이 종류를 올리는 중
  disabled: boolean; // 다른 종류를 올리는 중이면 true
  onUpload: (type: DocumentType, file: File) => void;
}

export function DocumentUploadRow({
  type,
  document,
  isUploading,
  disabled,
  onUpload,
}: DocumentUploadRowProps) {
  const meta = DOCUMENT_META[type];

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ''; // 같은 파일을 다시 골라도 change가 일어나도록 비움
    if (file !== undefined) onUpload(type, file);
  }

  function renderText() {
    if (isUploading) return `${meta.label} 올리는 중이에요…`;
    if (document === undefined) return `＋  ${meta.label} 올리기 · ${meta.formats}`;
    // 쪽수를 아직 모르면(null) 파일 이름까지만 보여 줌
    const pages = document.pageCount === null ? '' : ` · ${formatPageCount(document)}`;
    return `✓  ${meta.label} · ${document.fileName}${pages}`;
  }

  const stateClass = document === undefined || isUploading ? styles.empty : styles.loaded;

  return (
    <label className={`${styles.row} ${stateClass} ${disabled ? styles.disabled : ''}`}>
      <input
        className={styles.input}
        type="file"
        accept={meta.accept}
        disabled={disabled}
        onChange={handleChange}
      />
      <span className={styles.text}>{renderText()}</span>
    </label>
  );
}
