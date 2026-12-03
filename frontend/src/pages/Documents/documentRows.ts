// pages/Documents/documentRows.ts — '1. 자료 올리기' 카드의 줄 정보와 화면에 보일 글을 만드는 계산
// (피그마 자료 올리기) 제안서 · RFP · 발표 자료 세 줄. RFP는 예상 질문의 재료라 선택으로 둠
// 제안서는 필수 (12/2 인서 님 화면 기획 결정). Q&A 서버는 #272부터 제안서 없이도 시작하지만, 화면은 필수로 둠
// 발표 리허설과 스크립트 초안도 제안서가 있어야 시작함 (12/2 인서 님) — 판단은 getDocumentNotice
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

// 올릴 수 있는 파일 크기(MB, 1MB = 1024 × 1024 바이트) — 종류마다 다름 (12/3 인서 님)
// 백엔드 DocumentStorage.MAX_TEXT_DOCUMENT_BYTES · MAX_SLIDES_BYTES와 같음. 바꾸면 같이 바꾸기
// RFP·제안서 300MB: 엔진 글 뽑기 한도(320MB)보다 작게 (엔진 #295 배포 뒤 80→300). 엔진 한도는 늘 이보다 커야 함
// 서버도 업로드 주소를 줄 때 막지만, 보내기 전에 화면에서 먼저 알려 줌 (파일은 S3로 바로 가서 인그레스 한도와는 상관없음)
export const MAX_DOCUMENT_MB: Record<DocumentType, number> = {
  PROPOSAL_DOC: 300,
  RFP: 300,
  SLIDES: 300,
};

// 화면에 그리는 순서 — 제안서 → RFP → 발표 자료 (11/30 피그마)
// accept는 서버 DocumentService의 허용 확장자와 같음. .hwp·.hwpx는 엔진이 글을 뽑음 (12/1 은주 님, 배포용·암호 문서는 못 읽음)
export const UPLOAD_ROWS: UploadRowMeta[] = [
  {
    key: 'proposal',
    type: 'PROPOSAL_DOC',
    badge: '제안',
    label: '제안서 (필수)',
    hint: '발표와 숫자를 맞춰 보고 질문을 만드는 재료예요. 리허설·스크립트 전에 꼭 올려 주세요',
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

// 올리기 전에 크기 확인. 너무 크면 줄 아래에 보여 줄 문장, 괜찮으면 null (문장은 서버 오류 문구와 같음)
export function checkDocumentSize(type: DocumentType, sizeBytes: number): string | null {
  const maxMb = MAX_DOCUMENT_MB[type];
  if (sizeBytes <= maxMb * 1024 * 1024) return null;
  const kind = type === 'SLIDES' ? '발표 자료는' : 'RFP·제안서는';
  return `파일이 너무 커요. ${kind} ${maxMb}MB까지 올릴 수 있어요`;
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

// 자료가 있어야 하는 단계 — 질의응답 연습 · 발표 리허설 · 스크립트 초안 (12/2 인서 님: 제안서는 셋 다 필수)
export type DocumentNeed = 'qa' | 'rehearsal' | 'script';

// 안내 문장의 끝 (무엇을 할 수 있는지)
const NEED_ENDINGS: Record<DocumentNeed, string> = {
  qa: '질의응답 연습을 할 수 있어요',
  rehearsal: '발표 리허설을 할 수 있어요',
  script: '스크립트 초안을 만들 수 있어요',
};

// 그 단계에 빠진 자료의 이름 (제안서 → 발표 자료 순서). 다 있으면 빈 목록
export function getMissingDocuments(documents: DocumentResponse[], need: DocumentNeed): string[] {
  const proposal = findDocument(documents, 'PROPOSAL_DOC');
  const missing: string[] = [];
  if (proposal === undefined || proposal.extractStatus === 'FAILED') missing.push('제안서');
  if (need === 'script' && findDocument(documents, 'SLIDES') === undefined)
    missing.push('발표 자료');
  return missing;
}

// 그 단계에 필요한 자료가 빠졌으면 무엇이 빠졌는지 알려 주는 안내 문장, 다 있으면 null
// - 제안서: 셋 다 필요. 읽기에 실패한 제안서(FAILED)는 글이 없어서 안 올린 것과 같음. 읽는 중(PENDING)은 곧 끝나서 막지 않음
//   (읽는 중이면 질의응답 시작 전 화면이 getProposalReadingNotice로 따로 알려 줌)
// - 발표 자료: 스크립트 초안에만 필요 (장표를 읽어 초안을 씀)
export function getDocumentNotice(
  documents: DocumentResponse[],
  need: DocumentNeed,
): string | null {
  const missing = getMissingDocuments(documents, need);
  if (missing.length === 0) return null;
  const isProposalFailed = findDocument(documents, 'PROPOSAL_DOC')?.extractStatus === 'FAILED';
  const ending = NEED_ENDINGS[need];
  if (isProposalFailed && missing.length === 1)
    return `제안서를 읽지 못했어요. 다시 올려야 ${ending}`;
  const text = `${missing.join('와 ')}를 올려야 ${ending}`;
  return isProposalFailed ? `제안서를 읽지 못했어요. ${text}` : text;
}

// 질의응답 연습에 쓸 제안서가 없을 때 안내 (자료 올리기 · 질의응답 연습 시작 전 · 연습 화면에서 같이 씀)
export function getProposalNotice(documents: DocumentResponse[]): string | null {
  return getDocumentNotice(documents, 'qa');
}

// 제안서를 읽는 중(PENDING)일 때 알려 줄 문장, 아니면 null. 막지는 않음 — '다시 올려 주세요'로 오해하지 않게 따로 보여 줌 (#255 시훈 님)
export function getProposalReadingNotice(documents: DocumentResponse[]): string | null {
  const proposal = findDocument(documents, 'PROPOSAL_DOC');
  if (proposal?.extractStatus !== 'PENDING') return null;
  return '제안서를 읽는 중이에요. 잠시 뒤 다시 와 주세요';
}
