// pages/Documents/scriptImport.ts — 발표 대본 올리기 결과를 한 줄 문구로
import type { ScriptImportResult } from '@/types/api';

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
