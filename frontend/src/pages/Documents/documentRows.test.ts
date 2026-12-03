// 자료 올리기 — 올리기 전 크기 확인 (RFP·제안서·발표 자료 모두 300MB) · 질의응답에 필요한 제안서 안내
import { describe, expect, it } from 'vitest';
import type { DocumentResponse, ExtractStatus } from '@/types/api';
import {
  isScriptRequired,
  uploadRows,
  MAX_DOCUMENT_MB,
  checkDocumentSize,
  getDocumentNotice,
  getMissingDocuments,
  getProposalNotice,
  getProposalReadingNotice,
} from './documentRows';
import { getNextStepTitle } from './sideCards';

const MB = 1024 * 1024;

describe('checkDocumentSize', () => {
  it('RFP·제안서·발표 자료 모두 300MB — 엔진 글 뽑기 한도(320MB)보다 작음', () => {
    expect(MAX_DOCUMENT_MB).toEqual({ PROPOSAL_DOC: 300, RFP: 300, SLIDES: 300 });
  });

  it('한도까지는 올림', () => {
    expect(checkDocumentSize('RFP', 1 * MB)).toBeNull();
    expect(checkDocumentSize('RFP', 300 * MB)).toBeNull();
    expect(checkDocumentSize('PROPOSAL_DOC', 300 * MB)).toBeNull();
    expect(checkDocumentSize('SLIDES', 300 * MB)).toBeNull();
  });

  it('RFP·제안서도 예전 한도 80MB를 넘어도 올림', () => {
    expect(checkDocumentSize('RFP', 80 * MB + 1)).toBeNull();
    expect(checkDocumentSize('PROPOSAL_DOC', 80 * MB + 1)).toBeNull();
  });

  it('한도를 넘으면 보내지 않고 종류에 맞는 문장으로 알림', () => {
    expect(checkDocumentSize('RFP', 300 * MB + 1)).toBe(
      '파일이 너무 커요. RFP·제안서는 300MB까지 올릴 수 있어요',
    );
    expect(checkDocumentSize('PROPOSAL_DOC', 300 * MB + 1)).toBe(
      '파일이 너무 커요. RFP·제안서는 300MB까지 올릴 수 있어요',
    );
    expect(checkDocumentSize('SLIDES', 300 * MB + 1)).toBe(
      '파일이 너무 커요. 발표 자료는 300MB까지 올릴 수 있어요',
    );
  });
});

// 단계마다 필요한 자료가 있는지 (제안서는 셋 다, 발표 자료는 스크립트 초안만)
describe('getDocumentNotice', () => {
  function doc(type: DocumentResponse['type'], extractStatus: ExtractStatus): DocumentResponse {
    return { id: 1, type, fileName: 'a.pdf', version: 1, pageCount: 3, extractStatus };
  }
  const slides = doc('SLIDES', 'DONE');

  it('제안서가 없으면 질의응답·리허설·스크립트 모두 올려 달라는 안내 (발표 자료만 있어도)', () => {
    expect(getProposalNotice([slides, doc('RFP', 'DONE')])).toBe(
      '제안서를 올려야 질의응답 연습을 할 수 있어요',
    );
    expect(getDocumentNotice([slides], 'rehearsal')).toBe(
      '제안서를 올려야 발표 리허설을 할 수 있어요',
    );
    expect(getDocumentNotice([slides], 'script')).toBe(
      '제안서를 올려야 발표 스크립트를 수정할 수 있어요',
    );
  });

  it('스크립트 초안은 발표 자료도 있어야 함 — 빠진 것을 모두 알려 줌', () => {
    const proposal = doc('PROPOSAL_DOC', 'DONE');
    expect(getDocumentNotice([proposal], 'script')).toBe(
      '발표 자료를 올려야 발표 스크립트를 수정할 수 있어요',
    );
    expect(getDocumentNotice([], 'script')).toBe(
      '제안서와 발표 자료를 올려야 발표 스크립트를 수정할 수 있어요',
    );
    // 리허설·질의응답은 발표 자료가 없어도 막지 않음
    expect(getDocumentNotice([proposal], 'rehearsal')).toBeNull();
    expect(getDocumentNotice([proposal], 'qa')).toBeNull();
  });

  it('제안서를 못 읽었으면 다시 올려 달라는 안내', () => {
    const failed = doc('PROPOSAL_DOC', 'FAILED');
    expect(getProposalNotice([failed])).toBe(
      '제안서를 읽지 못했어요. 다시 올려야 질의응답 연습을 할 수 있어요',
    );
    expect(getDocumentNotice([failed, slides], 'rehearsal')).toBe(
      '제안서를 읽지 못했어요. 다시 올려야 발표 리허설을 할 수 있어요',
    );
    expect(getDocumentNotice([failed], 'script')).toBe(
      '제안서를 읽지 못했어요. 제안서와 발표 자료를 올려야 발표 스크립트를 수정할 수 있어요',
    );
  });

  it('다음 단계 카드 제목은 스크립트 초안에 빠진 자료를 알려 줌', () => {
    const proposal = doc('PROPOSAL_DOC', 'DONE');
    expect(getNextStepTitle(getMissingDocuments([], 'script'))).toBe(
      '제안서와 발표 자료를 먼저 올려 주세요.',
    );
    expect(getNextStepTitle(getMissingDocuments([slides], 'script'))).toBe(
      '제안서를 먼저 올려 주세요.',
    );
    expect(getNextStepTitle(getMissingDocuments([proposal], 'script'))).toBe(
      '발표 자료를 먼저 올려 주세요.',
    );
    expect(getNextStepTitle(getMissingDocuments([proposal, slides], 'script'))).toBe(
      '자료와 키워드가 준비됐어요.',
    );
  });

  it('제안서를 읽는 중이면 막지 않고 읽는 중이라고만 알려 줌', () => {
    const reading = [doc('PROPOSAL_DOC', 'PENDING')];
    expect(getProposalNotice(reading)).toBeNull();
    expect(getProposalReadingNotice(reading)).toBe(
      '제안서를 읽는 중이에요. 잠시 뒤 다시 와 주세요',
    );
    expect(getProposalReadingNotice([doc('PROPOSAL_DOC', 'DONE')])).toBeNull();
    expect(getProposalReadingNotice([doc('PROPOSAL_DOC', 'FAILED')])).toBeNull();
    expect(getProposalReadingNotice([])).toBeNull();
  });

  it('제안서를 올렸으면(읽는 중 포함) 막지 않음', () => {
    expect(getProposalNotice([doc('PROPOSAL_DOC', 'DONE')])).toBeNull();
    expect(getDocumentNotice([doc('PROPOSAL_DOC', 'PENDING'), slides], 'script')).toBeNull();
  });
});

describe('전략별 필수 자료 (12/3)', () => {
  function doc(type: DocumentResponse['type']): DocumentResponse {
    return { id: 1, type, fileName: 'a.pdf', version: 1, pageCount: 3, extractStatus: 'DONE' };
  }
  const ALL = [doc('PROPOSAL_DOC'), doc('RFP'), doc('SLIDES')];

  it('설득형: 리허설·질의응답엔 제안서·RFP·발표 자료·발표 대본 모두', () => {
    expect(
      getMissingDocuments([], 'rehearsal', { strategy: 'PERSUASIVE', hasScript: false }),
    ).toEqual(['제안서', 'RFP', '발표 자료', '발표 대본']);
    expect(getDocumentNotice(ALL, 'qa', { strategy: 'PERSUASIVE', hasScript: false })).toBe(
      '발표 대본을 올려야 질의응답 연습을 할 수 있어요',
    );
    expect(getDocumentNotice(ALL, 'qa', { strategy: 'PERSUASIVE', hasScript: true })).toBeNull();
  });

  it('설득형: 스크립트 화면은 대본 없이 열림', () => {
    expect(
      getMissingDocuments(ALL, 'script', { strategy: 'PERSUASIVE', hasScript: false }),
    ).toEqual([]);
  });

  it('청중 참여형: 발표 자료·발표 대본만, 제안서·RFP는 없어도 됨', () => {
    const slidesOnly = [doc('SLIDES')];
    expect(
      getMissingDocuments(slidesOnly, 'rehearsal', { strategy: 'ENGAGEMENT', hasScript: true }),
    ).toEqual([]);
    expect(getDocumentNotice([], 'rehearsal', { strategy: 'ENGAGEMENT', hasScript: false })).toBe(
      '발표 자료와 발표 대본을 올려야 발표 리허설을 할 수 있어요',
    );
  });

  it('전략이 없으면 예전 규칙 (제안서 필수, 대본 안 봄)', () => {
    expect(getMissingDocuments([doc('SLIDES')], 'qa')).toEqual(['제안서']);
  });

  it('줄 이름에 전략별 (필수)·(선택)', () => {
    expect(uploadRows('ENGAGEMENT').map((row) => row.label)).toEqual([
      '제안서 (선택)',
      'RFP (선택)',
      '발표 자료 (필수)',
    ]);
    expect(uploadRows('PERSUASIVE').map((row) => row.label)).toEqual([
      '제안서 (필수)',
      'RFP (필수)',
      '발표 자료 (필수)',
    ]);
    expect(isScriptRequired('PERSUASIVE')).toBe(true);
    expect(isScriptRequired(null)).toBe(false);
  });
});
