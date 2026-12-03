// pages/Documents/scriptImport.ts — 발표 대본 올리기 결과를 한 줄 문구로
import type { ScriptImportedFile, ScriptImportResult, ScriptSlide } from '@/types/api';
import { formatMonthDay, formatTime } from '@/utils/date';

// 올린 대본 줄의 파일 글 — 파일 이름과 올린 때. 예) '발표대본.docx · 12.04 14:20'
export function getImportedFileText(file: ScriptImportedFile): string {
  return `${file.fileName} · ${formatMonthDay(file.importedAt)} ${formatTime(file.importedAt)}`;
}

// 대본 파일 한도 — 백엔드 multipart 한도(application.yaml max-file-size 50MB)와 같게
export const SCRIPT_MAX_MB = 50;

// 너무 크면 줄 아래에 보여 줄 문장, 괜찮으면 null
export function checkScriptSize(sizeBytes: number): string | null {
  return sizeBytes <= SCRIPT_MAX_MB * 1024 * 1024
    ? null
    : `대본 파일이 너무 커요. ${SCRIPT_MAX_MB}MB까지 올릴 수 있어요`;
}

// 이미 글이 있는 장 수 (대본을 넣으면 덮어써질 수 있는 장)
export function filledSlideCount(slides: ScriptSlide[]): number {
  return slides.filter((slide) => slide.text.trim() !== '').length;
}

export function describeImport(result: ScriptImportResult): string {
  const parts = [
    result.splitBy === 'MARKER'
      ? `대본의 장 표시대로 ${result.slideCount}장 중 ${result.filledCount}장에 넣었어요.`
      : `장 표시가 없어서 문단을 차례대로 ${result.slideCount}장 중 ${result.filledCount}장에 나눠 넣었어요. 장 경계를 확인해 주세요.`,
  ];
  if (result.ignoredSlideNos.length > 0) {
    parts.push(`발표 자료에 없는 ${result.ignoredSlideNos.join(', ')}장은 넣지 않았어요.`);
  }
  if (result.truncatedCount > 0) {
    parts.push(`${result.truncatedCount}장은 5000자가 넘어 뒷부분을 잘랐어요.`);
  }
  return parts.join(' ');
}
