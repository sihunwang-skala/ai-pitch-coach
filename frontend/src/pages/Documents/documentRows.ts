// pages/Documents/documentRows.ts — '1. 자료 올리기' 카드의 줄 정보와 화면에 보일 글을 만드는 계산
// (피그마 자료 올리기) 제안서 · RFP · 발표 자료 세 줄. RFP는 예상 질문의 재료라 선택으로 둠
// 제안서는 필수 — 질의응답 서버가 제안서 글이 없으면 연습을 시작하지 않음 (접속권 API 409 QA_NEEDS_PROPOSAL)
import type { DocumentResponse, DocumentType, ExtractStatus } from '@/types/api';

export interface UploadRowMeta {
  key: string;
  type: DocumentType; // 서버에 보낼 종류
  badge: string; // 왼쪽 네모 안 글자
  label: string;
  hint: string; // 이름 아래 설명
  accept: string; // 파일 선택 창에서 고를 수 있는 확장자
  formats: string; // 안 올린 칸에 보여 줄 올릴 수 있는 형식 (accept와 같은 것)
  unit: string; // 분량 단위
}

// 올릴 수 있는 파일 크기(MB) — 백엔드 DocumentStorage.MAX_SIZE_BYTES와 같음
// 서버도 업로드 주소를 줄 때 막지만, 보내기 전에 화면에서 먼저 알려 줌 (파일은 S3로 바로 가서 인그레스 한도와는 상관없음)
export const MAX_DOCUMENT_MB = 50;

// 화면에 그리는 순서 — 제안서 → RFP → 발표 자료 (11/30 피그마)
// accept는 서버 DocumentService의 허용 확장자와 같음. .hwp·.hwpx는 엔진이 글을 뽑음 (12/1 은주 님, 배포용·암호 문서는 못 읽음)
export const UPLOAD_ROWS: UploadRowMeta[] = [
  {
    key: 'proposal',
    type: 'PROPOSAL_DOC',
    badge: '제안',
    label: '제안서 (필수)',
    hint: '질의응답 질문과 숫자 대조의 기준이 돼요',
    accept: '.pdf,.docx,.hwp,.hwpx',
    formats: 'PDF · Word(.docx) · 한글(.hwp·.hwpx)',
    unit: '쪽',
  },
  {
    key: 'rfp',
    type: 'RFP',
    badge: 'RFP',
    label: 'RFP (선택)',
    hint: '예상 질문을 뽑는 재료가 돼요',
    accept: '.pdf,.docx,.hwp,.hwpx',
    formats: 'PDF · Word(.docx) · 한글(.hwp·.hwpx)',
    unit: '쪽',
  },
  {
    key: 'slides',
    type: 'SLIDES',
    badge: 'PPT',
    label: '발표 자료',
    hint: '스크립트 초안의 재료가 돼요',
    accept: '.pdf,.pptx',
    formats: 'PDF · PowerPoint(.pptx)',
    unit: '장',
  },
];

// 올리기 전에 크기 확인. 너무 크면 줄 아래에 보여 줄 문장, 괜찮으면 null
export function checkDocumentSize(sizeBytes: number): string | null {
  if (sizeBytes <= MAX_DOCUMENT_MB * 1024 * 1024) return null;
  return `파일이 너무 커요. ${MAX_DOCUMENT_MB}MB까지 올릴 수 있어요`;
}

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

// 질의응답 연습에 쓸 제안서가 없을 때 보여 줄 안내 (자료 올리기 · 질의응답 연습 시작 전에 같이 씀)
export const NEEDS_PROPOSAL_TEXT = '제안서를 올려야 질의응답 연습을 할 수 있어요';
export const PROPOSAL_FAILED_TEXT =
  '제안서를 읽지 못했어요. 다시 올려야 질의응답 연습을 할 수 있어요';

// 질의응답 연습을 막아야 하면 그 안내 문장, 괜찮으면 null
// 읽기에 실패한 제안서(FAILED)는 글이 없어서 안 올린 것과 같음. 읽는 중(PENDING)은 곧 끝나서 막지 않음
// (그래도 글이 없으면 접속권 API가 409로 막고, 연습 화면이 자료 올리기로 안내함)
export function getProposalNotice(documents: DocumentResponse[]): string | null {
  const proposal = findDocument(documents, 'PROPOSAL_DOC');
  if (proposal === undefined) return NEEDS_PROPOSAL_TEXT;
  if (proposal.extractStatus === 'FAILED') return PROPOSAL_FAILED_TEXT;
  return null;
}
