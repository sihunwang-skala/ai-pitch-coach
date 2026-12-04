// pages/Documents/components/ScriptImportRow.tsx — '1. 자료 올리기'의 마지막 줄 '발표 대본 (선택)' (12/3 멘토링 뒤 추가)
// 대본 파일(txt·docx·pdf)의 글을 장마다 나눠 발표 스크립트에 넣음. 파일은 저장하지 않고 이름과 올린 때만 서버에 남음
// → 다시 들어와도 스크립트 응답의 importedFile로 다른 문서처럼 올린 줄을 보여 줌. ✕를 누르면 확인 뒤 대본 기록과 모든 장의 글을 비움
// 장 수를 알아야 나눌 수 있어서 발표 자료를 올린 뒤에만 누를 수 있음
import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { syncScript } from '@/api/script';
import { queryKeys } from '@/api/queryKeys';
import shared from '@/pages/Rehearsal/shared.module.css';
import { useDeleteScriptImportMutation, useImportScriptMutation } from '@/queries/script';
import type { ScriptImportResult } from '@/types/api';
import {
  SCRIPT_MAX_MB,
  checkScriptSize,
  describeImport,
  filledSlideCount,
  getImportedFileText,
} from '../scriptImport';
import styles from './cards.module.css';
import { DeleteScriptDialog } from './DeleteScriptDialog';
import { CloseIcon, UploadIcon } from './icons';

const ACCEPT = '.txt,.md,.docx,.pdf';

interface ScriptImportRowProps {
  proposalId: number;
  hasSlides: boolean; // 발표 자료를 올렸는지
  disabled: boolean; // 다른 자료를 올리거나 지우는 중
  required: boolean; // 제안 전략상 필수인지 (12/3: 설득형·청중 참여형은 필수)
}

export function ScriptImportRow({
  proposalId,
  hasSlides,
  disabled,
  required,
}: ScriptImportRowProps) {
  const label = `발표 대본 (${required ? '필수' : '선택'})`;
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const [sizeError, setSizeError] = useState<string | null>(null);
  // 이 화면에서 방금 올린 결과 — 몇 장에 넣었는지 문구로 보여 줌 (다시 들어오면 없어서 줄 설명을 보여 줌)
  const [lastResult, setLastResult] = useState<ScriptImportResult | null>(null);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);
  const importScript = useImportScriptMutation(proposalId);
  const removeImport = useDeleteScriptImportMutation(proposalId);
  const queryClient = useQueryClient();
  // 올린 대본 기록은 스크립트 응답에 같이 옴 (필수 자료 판단 · 스크립트 화면과 같은 캐시)
  const script = useQuery({
    queryKey: queryKeys.script(proposalId),
    queryFn: () => syncScript(proposalId),
  });
  const imported = script.data?.importedFile ?? null;
  const [isChecking, setIsChecking] = useState(false); // 덮어쓸 글이 있는지 스크립트를 받는 중
  const isBusy = importScript.isPending || removeImport.isPending || isChecking;
  const isDisabled = disabled || !hasSlides || isBusy || script.isPending;

  async function upload(file: File) {
    setSizeError(null);
    importScript.reset();
    removeImport.reset();
    // 대본은 백엔드를 거치는 multipart라 서버 한도(50MB)로 따로 봄 — 문서 올리기 한도(#294)와 다를 수 있어서 (#306 지원 님)
    const tooBig = checkScriptSize(file.size);
    if (tooBig !== null) {
      setSizeError(tooBig);
      return;
    }
    // 이미 글이 있는 장이 있으면 덮어써도 되는지 물어봄 — 대본을 넣으면 되돌릴 수 없어서 (#306 승민 님·은주 님)
    setIsChecking(true);
    try {
      const latest = await queryClient.fetchQuery({
        queryKey: queryKeys.script(proposalId),
        queryFn: () => syncScript(proposalId),
      });
      const filled = filledSlideCount(latest.slides);
      if (
        filled > 0 &&
        !window.confirm(
          `스크립트에 이미 글이 있는 장이 ${filled}장 있어요. 대본을 넣으면 대본에 있는 장의 글은 덮어써지고 되돌릴 수 없어요. 계속할까요?`,
        )
      ) {
        return;
      }
    } catch (cause) {
      setSizeError(cause instanceof Error ? cause.message : '스크립트를 확인하지 못했어요.');
      return;
    } finally {
      setIsChecking(false);
    }
    importScript.mutate(file, { onSuccess: (result) => setLastResult(result) });
  }

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file !== undefined) void upload(file);
  }

  function handleDrop(event: DragEvent<HTMLButtonElement>) {
    event.preventDefault();
    setIsDragOver(false);
    const file = event.dataTransfer.files[0];
    if (!isDisabled && file !== undefined) void upload(file);
  }

  // ✕ → 확인 창의 '지우기': 대본 기록과 모든 장의 글을 비움
  function handleConfirmDelete() {
    setIsConfirmingDelete(false);
    setSizeError(null);
    importScript.reset();
    setLastResult(null);
    removeImport.mutate();
  }

  const errorMessage =
    sizeError ?? importScript.error?.message ?? removeImport.error?.message ?? null;
  const hint = hasSlides
    ? '올리면 발표 스크립트에 장마다 나눠 넣어요. “[슬라이드 3]”이나 “3장” 표시가 있으면 그 장에 넣어요'
    : '발표 자료를 먼저 올려 주세요. 장 수에 맞춰 나눠 넣어요';

  return (
    <li className={`${styles.row} ${imported === null ? styles.emptyRow : ''}`}>
      {imported === null ? (
        <button
          type="button"
          className={`${styles.slot} ${isDragOver ? styles.dragOver : ''}`}
          aria-label={`${label} 올리기`}
          aria-busy={isBusy}
          disabled={isDisabled}
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            if (!isDisabled) setIsDragOver(true);
          }}
          onDragLeave={() => setIsDragOver(false)}
          onDrop={handleDrop}
        >
          <svg className={styles.dashFrame} aria-hidden="true">
            <rect />
          </svg>
          <span className={styles.fileType} aria-hidden="true">
            대본
          </span>
          <span className={styles.names}>
            <strong className={styles.name}>{label}</strong>
            <span className={styles.sub}>{hint}</span>
            <span className={styles.formats}>
              텍스트(.txt) · Word(.docx) · PDF · {SCRIPT_MAX_MB}MB까지
            </span>
          </span>
          {importScript.isPending ? (
            <span className={styles.slotBusy}>넣는 중…</span>
          ) : (
            <span className={styles.slotIcon} aria-hidden="true">
              <UploadIcon />
            </span>
          )}
        </button>
      ) : (
        // 다른 문서의 올린 줄(UploadCard FilledRow)과 같은 모양
        <div className={styles.line}>
          <span className={styles.fileType} aria-hidden="true">
            대본
          </span>
          <span className={styles.names}>
            <strong className={styles.name}>{label}</strong>
            <span className={styles.sub}>
              {lastResult !== null ? describeImport(lastResult) : hint}
            </span>
          </span>
          <div className={styles.file}>
            <span className={styles.fileName}>{getImportedFileText(imported)}</span>
            <span className={`${shared.chip} ${shared.good} ${styles.chip}`}>올림</span>
          </div>
          <button
            type="button"
            className={styles.removeButton}
            aria-label={`${label} ${imported.fileName} 지우기`}
            disabled={disabled || isBusy}
            onClick={() => setIsConfirmingDelete(true)}
          >
            <CloseIcon />
          </button>
        </div>
      )}
      <input
        ref={inputRef}
        className={styles.fileInput}
        type="file"
        accept={ACCEPT}
        aria-label="발표 대본 파일 고르기"
        tabIndex={-1}
        onChange={handleChange}
      />
      {errorMessage !== null && (
        <p className={shared.error} role="alert">
          {errorMessage}
        </p>
      )}
      {isConfirmingDelete && (
        <DeleteScriptDialog
          onConfirm={handleConfirmDelete}
          onClose={() => setIsConfirmingDelete(false)}
        />
      )}
    </li>
  );
}
