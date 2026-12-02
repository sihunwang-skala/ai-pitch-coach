// 자료 올리기 — 올리기 전 크기 확인 (배포 인그레스 한도 20MB) · 질의응답에 필요한 제안서 안내
import { describe, expect, it } from 'vitest';
import type { DocumentResponse, ExtractStatus } from '@/types/api';
import {
  MAX_DOCUMENT_MB,
  NEEDS_PROPOSAL_TEXT,
  PROPOSAL_FAILED_TEXT,
  checkDocumentSize,
  getProposalNotice,
} from './documentRows';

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

// 질의응답에 꼭 필요한 제안서가 있는지
describe('getProposalNotice', () => {
  function doc(type: DocumentResponse['type'], extractStatus: ExtractStatus): DocumentResponse {
    return { id: 1, type, fileName: 'a.pdf', version: 1, pageCount: 3, extractStatus };
  }

  it('제안서가 없으면 올려 달라는 안내 (발표 자료만 있어도)', () => {
    expect(getProposalNotice([])).toBe(NEEDS_PROPOSAL_TEXT);
    expect(getProposalNotice([doc('SLIDES', 'DONE'), doc('RFP', 'DONE')])).toBe(
      NEEDS_PROPOSAL_TEXT,
    );
  });

  it('제안서를 못 읽었으면 다시 올려 달라는 안내', () => {
    expect(getProposalNotice([doc('PROPOSAL_DOC', 'FAILED')])).toBe(PROPOSAL_FAILED_TEXT);
  });

  it('제안서를 올렸으면(읽는 중 포함) 막지 않음', () => {
    expect(getProposalNotice([doc('PROPOSAL_DOC', 'DONE')])).toBeNull();
    expect(getProposalNotice([doc('PROPOSAL_DOC', 'PENDING')])).toBeNull();
  });
});
