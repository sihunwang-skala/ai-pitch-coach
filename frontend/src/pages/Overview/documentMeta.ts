// pages/Overview/documentMeta.ts — 문서 종류별 표시 정보와 목록에서 문서를 찾는 함수
import type { DocumentResponse, DocumentType } from '@/types/api';

interface DocumentMeta {
  label: string; // 화면에 보이는 이름
  accept: string; // 파일 선택 창에서 고를 수 있는 확장자
  formats: string; // 안내에 보여 주는 형식
  unit: string; // 분량 단위
}

// 화면에 그리는 순서 (서버 목록 순서와 무관하게 항상 이 순서)
export const DOCUMENT_TYPES: DocumentType[] = ['RFP', 'PROPOSAL_DOC', 'SLIDES'];

export const DOCUMENT_META: Record<DocumentType, DocumentMeta> = {
  RFP: { label: 'RFP', accept: '.pdf,.docx', formats: 'PDF·DOCX', unit: '쪽' },
  PROPOSAL_DOC: { label: '제안서', accept: '.pdf,.docx', formats: 'PDF·DOCX', unit: '쪽' },
  SLIDES: { label: '발표 자료', accept: '.pdf,.pptx', formats: 'PDF·PPTX', unit: '장' },
};

// 아직 올리지 않은 종류는 목록에 없으므로 undefined
export function findDocument(
  documents: DocumentResponse[],
  type: DocumentType,
): DocumentResponse | undefined {
  return documents.find((document) => document.type === type);
}

// 쪽수는 추출 전이면 null → '—'
export function formatPageCount(document: DocumentResponse): string {
  if (document.pageCount === null) return '—';
  return `${document.pageCount}${DOCUMENT_META[document.type].unit}`;
}
