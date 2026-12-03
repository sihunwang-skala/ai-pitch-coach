import { describe, expect, it } from 'vitest';
import { checkScriptSize, describeImport, getImportedFileText } from './scriptImport';

describe('getImportedFileText', () => {
  it('올린 대본은 파일 이름과 올린 때', () => {
    expect(
      getImportedFileText({ fileName: '발표대본.docx', importedAt: '2026-12-04T14:20:31.123' }),
    ).toBe('발표대본.docx · 12.04 14:20');
  });
});

describe('describeImport', () => {
  it('장 표시로 나눴으면 넣은 장 수만', () => {
    expect(
      describeImport({
        slideCount: 12,
        filledCount: 10,
        splitBy: 'MARKER',
        ignoredSlideNos: [],
        truncatedCount: 0,
      }),
    ).toBe('대본의 장 표시대로 12장 중 10장에 넣었어요.');
  });

  it('차례대로 나눴으면 확인을 부탁하고, 빠진 장·잘린 장도 알림', () => {
    const text = describeImport({
      slideCount: 3,
      filledCount: 3,
      splitBy: 'ORDER',
      ignoredSlideNos: [5, 7],
      truncatedCount: 1,
    });
    expect(text).toContain('장 경계를 확인해 주세요');
    expect(text).toContain('5, 7장은 넣지 않았어요');
    expect(text).toContain('1장은 5000자가 넘어');
  });
});

describe('checkScriptSize', () => {
  it('50MB까지는 통과, 넘으면 문장', () => {
    expect(checkScriptSize(50 * 1024 * 1024)).toBeNull();
    expect(checkScriptSize(50 * 1024 * 1024 + 1)).toContain('50MB');
  });
});
