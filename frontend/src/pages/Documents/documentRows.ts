// pages/Documents/documentRows.ts — '1. 자료 올리기' 카드의 줄 정보와 화면에 보일 글을 만드는 계산
// (피그마 자료 올리기) 제안서 · RFP · 발표 자료 세 줄. RFP는 예상 질문의 재료라 선택으로 둠
// 제안서는 필수 (12/2 인서 님 화면 기획 결정). Q&A 서버는 #272부터 제안서 없이도 시작하지만, 화면은 필수로 둠
// 발표 리허설과 스크립트 초안도 제안서가 있어야 시작함 (12/2 인서 님) — 판단은 getDocumentNotice
import type {
  DocumentResponse,
  DocumentType,
  ExtractStatus,
  PresentationStrategy,
} from '@/types/api';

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
    hint: '발표 스크립트의 재료가 돼요',
    accept: '.pdf,.pptx',
    formats: 'PDF · PowerPoint(.pptx)',
    unit: '장',
  },
];

// 전략에 맞춰 줄 이름 뒤에 (필수)·(선택)을 붙임 (12/3 인서 님). 기준은 리허설 단계의 필수 자료(가장 많음)
// 전략을 안 골랐으면 예전 이름 그대로 (제안서 (필수) · RFP (선택) · 발표 자료)
export function uploadRows(strategy: PresentationStrategy | null): UploadRowMeta[] {
  if (strategy !== 'PERSUASIVE' && strategy !== 'ENGAGEMENT') return UPLOAD_ROWS;
  const required = requiredDocuments(strategy, 'rehearsal');
  const isRequired: Record<DocumentType, boolean> = {
    PROPOSAL_DOC: required.proposal,
    RFP: required.rfp,
    SLIDES: required.slides,
  };
  return UPLOAD_ROWS.map((row) => ({
    ...row,
    label: `${row.label.replace(/ \((필수|선택)\)$/, '')} (${isRequired[row.type] ? '필수' : '선택'})`,
  }));
}

// 발표 대본 줄이 필수인지 (전략을 안 골랐으면 선택)
export function isScriptRequired(strategy: PresentationStrategy | null): boolean {
  return requiredDocuments(strategy, 'rehearsal').script;
}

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

// 필수 자료를 정하는 데 쓰는 값 — 제안 전략과, 발표 대본(스크립트에 글이 있는 장)이 있는지
// 발표 대본은 파일로 저장하지 않아서(대본 올리기는 스크립트에 글만 넣음) "스크립트에 글이 있는 장이 있음"으로 봄
export interface RequirementContext {
  strategy: PresentationStrategy | null;
  hasScript: boolean;
}

// 전략을 안 고른 예전 제안 — 예전 규칙 그대로 (제안서 필수, 스크립트 초안에만 발표 자료)
export const LEGACY_REQUIREMENT: RequirementContext = { strategy: null, hasScript: true };

export interface RequiredDocuments {
  proposal: boolean; // 제안서
  rfp: boolean; // RFP
  slides: boolean; // 발표 자료(PPT)
  script: boolean; // 발표 대본
}

// 전략 · 단계별 필수 자료 (12/3 인서 님)
// - 1. 설득형 제안 발표: 제안서 · RFP · PPT · 발표 대본 모두 필수
// - 2. 청중 참여형: PPT · 발표 대본만 필수
// - 전략을 안 고름(예전 제안)·기업 발표(빠진 전략, 예전에 고른 제안): 예전 규칙
// 발표 대본은 스크립트 화면에서 쓰는 것이라, 스크립트 화면은 대본 없이도 열림 (리허설·질의응답부터 필요)
export function requiredDocuments(
  strategy: PresentationStrategy | null,
  need: DocumentNeed,
): RequiredDocuments {
  const beforeScript = need === 'script';
  if (strategy === 'PERSUASIVE') {
    return { proposal: true, rfp: true, slides: true, script: !beforeScript };
  }
  if (strategy === 'ENGAGEMENT') {
    return { proposal: false, rfp: false, slides: true, script: !beforeScript };
  }
  return { proposal: true, rfp: false, slides: beforeScript, script: false };
}

// 안내 문장의 끝 (무엇을 할 수 있는지)
const NEED_ENDINGS: Record<DocumentNeed, string> = {
  qa: '질의응답 연습을 할 수 있어요',
  rehearsal: '발표 리허설을 할 수 있어요',
  script: '발표 스크립트를 수정할 수 있어요',
};

// 올렸고 읽기에 실패하지 않은 문서인지. 읽기에 실패한 문서(FAILED)는 글이 없어서 안 올린 것과 같음
function isReady(documents: DocumentResponse[], type: DocumentType): boolean {
  const document = findDocument(documents, type);
  return document !== undefined && document.extractStatus !== 'FAILED';
}

// 그 단계에 빠진 자료의 이름 (제안서 → RFP → 발표 자료 → 발표 대본 순서). 다 있으면 빈 목록
export function getMissingDocuments(
  documents: DocumentResponse[],
  need: DocumentNeed,
  context: RequirementContext = LEGACY_REQUIREMENT,
): string[] {
  const required = requiredDocuments(context.strategy, need);
  const missing: string[] = [];
  if (required.proposal && !isReady(documents, 'PROPOSAL_DOC')) missing.push('제안서');
  if (required.rfp && !isReady(documents, 'RFP')) missing.push('RFP');
  if (required.slides && findDocument(documents, 'SLIDES') === undefined) missing.push('발표 자료');
  if (required.script && !context.hasScript) missing.push('발표 대본');
  return missing;
}

// 끝 글자에 받침이 있는지 (한글이 아니면 없음으로: RFP를 · RFP와)
function hasFinalConsonant(word: string): boolean {
  const code = word.charCodeAt(word.length - 1) - 0xac00;
  return code >= 0 && code <= 11171 && code % 28 !== 0;
}

// 빠진 자료 이름 + 목적격 조사 — 둘이면 '제안서와 발표 자료를', 셋 이상이면 '제안서, RFP, 발표 대본을'
export function joinWithParticle(items: string[]): string {
  const last = items[items.length - 1];
  const particle = hasFinalConsonant(last) ? '을' : '를';
  if (items.length === 2) {
    const [first] = items;
    return `${first}${hasFinalConsonant(first) ? '과' : '와'} ${last}${particle}`;
  }
  return `${items.join(', ')}${particle}`;
}

// 그 단계에 필요한 자료가 빠졌으면 무엇이 빠졌는지 알려 주는 안내 문장, 다 있으면 null
// 읽는 중(PENDING)인 제안서는 곧 끝나서 막지 않음 (읽는 중이면 질의응답 시작 전 화면이 getProposalReadingNotice로 따로 알려 줌)
export function getDocumentNotice(
  documents: DocumentResponse[],
  need: DocumentNeed,
  context: RequirementContext = LEGACY_REQUIREMENT,
): string | null {
  const missing = getMissingDocuments(documents, need, context);
  if (missing.length === 0) return null;
  const isProposalFailed =
    missing.includes('제안서') &&
    findDocument(documents, 'PROPOSAL_DOC')?.extractStatus === 'FAILED';
  const ending = NEED_ENDINGS[need];
  if (isProposalFailed && missing.length === 1)
    return `제안서를 읽지 못했어요. 다시 올려야 ${ending}`;
  const text = `${joinWithParticle(missing)} 올려야 ${ending}`;
  return isProposalFailed ? `제안서를 읽지 못했어요. ${text}` : text;
}

// 질의응답 연습에 빠진 자료 안내 (질의응답 연습 시작 전 · 연습 화면에서 같이 씀)
export function getProposalNotice(
  documents: DocumentResponse[],
  context: RequirementContext = LEGACY_REQUIREMENT,
): string | null {
  return getDocumentNotice(documents, 'qa', context);
}

// 제안서를 읽는 중(PENDING)일 때 알려 줄 문장, 아니면 null. 막지는 않음 — '다시 올려 주세요'로 오해하지 않게 따로 보여 줌 (#255 시훈 님)
export function getProposalReadingNotice(documents: DocumentResponse[]): string | null {
  const proposal = findDocument(documents, 'PROPOSAL_DOC');
  if (proposal?.extractStatus !== 'PENDING') return null;
  return '제안서를 읽는 중이에요. 잠시 뒤 다시 와 주세요';
}
