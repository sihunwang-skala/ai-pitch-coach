// 자료 올리기 — 올리기 전 크기 확인 (배포 인그레스 한도 20MB)
import { describe, expect, it } from 'vitest';
import { MAX_DOCUMENT_MB, checkDocumentSize } from './documentRows';

const MB = 1024 * 1024;

describe('checkDocumentSize', () => {
  it('한도까지는 올림', () => {
    expect(checkDocumentSize(1 * MB)).toBeNull();
    expect(checkDocumentSize(MAX_DOCUMENT_MB * MB)).toBeNull();
  });

  it('한도를 넘으면 보내지 않고 문장으로 알림', () => {
    expect(checkDocumentSize(MAX_DOCUMENT_MB * MB + 1)).toBe(
      `파일이 너무 커요. ${MAX_DOCUMENT_MB}MB까지 올릴 수 있어요`,
    );
  });
});
