// pages/Documents/documentRows.ts — '1. 자료 올리기' 카드의 줄 정보와 화면에 보일 글을 만드는 계산
// (피그마 자료 올리기) 제안서 · RFP · 발표 자료 세 줄. RFP·제안서는 숫자 대조와 예상 질문의 재료라 선택으로 둠
import type { DocumentResponse, DocumentType, ExtractStatus } from '@/types/api';

export interface UploadRowMeta {
  key: string;
  type: DocumentType; // 서버에 보낼 종류
  badge: string; // 왼쪽 네모 안 글자
  label: string;
  hint: string; // 이름 아래 설명
  filledHint?: string; // 올린 뒤에 대신 보일 설명 (없으면 hint 그대로)
  accept: string; // 파일 선택 창에서 고를 수 있는 확장자
  unit: string; // 분량 단위
}

// 화면에 그리는 순서 — 제안서 → RFP → 발표 자료 (11/30 피그마)
export const UPLOAD_ROWS: UploadRowMeta[] = [
  {
    key: 'proposal',
    type: 'PROPOSAL_DOC',
    badge: '제안',
    label: '제안서 (선택)',
    hint: '말한 숫자를 맞춰 보는 기준이 돼요',
    accept: '.pdf,.docx',
    unit: '쪽',
  },
  {
    key: 'rfp',
    type: 'RFP',
    badge: 'RFP',
    label: 'RFP (선택)',
    hint: '예상 질문을 뽑는 재료가 돼요',
    accept: '.pdf,.docx', // 서버 DocumentService의 허용 확장자와 같음
    unit: '쪽',
  },
  {
    key: 'slides',
    type: 'SLIDES',
    badge: 'PPT',
    label: '발표 자료',
    hint: '스크립트 초안의 재료가 돼요',
    filledHint: '다시 올리면 스크립트가 새로 만들어져요', // 서버가 옛 스크립트를 지우고 새 자료로 다시 만듦 (쓴 글도 사라짐)
    accept: '.pdf,.pptx',
    unit: '장',
  },
];

// 상태 칩의 글과 색 (색 이름은 Rehearsal/shared.module.css의 칩 색)
export interface StatusChip {
  text: string;
  tone: 'good' | 'neutral' | 'bad';
}

// 목록에서 그 종류의 문서를 찾음. 아직 안 올렸으면 undefined
export function findDocument(
  documents: DocumentResponse[],
  type: DocumentType,
): DocumentResponse | undefined {
  return documents.find((document) => document.type === type);
}

// 파일 이름 옆에 분량을 붙인 글. 예) '03_발표자료_v1.pptx · 18장'
export function getFileText(document: DocumentResponse, unit: string): string {
  const pages = document.pageCount === null ? '' : ` · ${document.pageCount}${unit}`;
  return `${document.fileName}${pages}`;
}

// 추출 상태 → 칩의 글과 색
export function getStatusChip(status: ExtractStatus): StatusChip {
  if (status === 'DONE') return { text: '올림', tone: 'good' };
  if (status === 'PENDING') return { text: '준비 중', tone: 'neutral' };
  return { text: '올리기 실패', tone: 'bad' };
}

// 줄들 가운데 올린 것이 몇 개인지 ('3개 중 N개 올림'의 N)
export function countUploaded(documents: DocumentResponse[]): number {
  return UPLOAD_ROWS.filter((row) => findDocument(documents, row.type) !== undefined).length;
}
