// src/mocks/documents.ts — 문서 목록 응답 예시 (백엔드 문서 API가 생기기 전까지 사용)
import type { DocumentResponse, DocumentType } from '@/types/api';

// 문서 3종을 모두 올린 경우 (피그마 예시 값)
export const MOCK_DOCUMENTS: DocumentResponse[] = [
  {
    id: 1,
    type: 'RFP',
    fileName: '01_RFP_AI상담플랫폼.pdf',
    version: 1,
    pageCount: 48,
    extractStatus: 'DONE',
  },
  {
    id: 2,
    type: 'PROPOSAL_DOC',
    fileName: '02_제안서_v2.pdf',
    version: 2,
    pageCount: 86,
    extractStatus: 'DONE',
  },
  {
    id: 3,
    type: 'SLIDES',
    fileName: '03_발표자료_v1.pptx',
    version: 1,
    pageCount: 12,
    extractStatus: 'DONE',
  },
];

// 발표 자료는 아직 없고, 제안서는 추출 전인 경우
export const MOCK_DOCUMENTS_PARTIAL: DocumentResponse[] = [
  {
    id: 1,
    type: 'RFP',
    fileName: '01_RFP_AI상담플랫폼.pdf',
    version: 1,
    pageCount: 48,
    extractStatus: 'DONE',
  },
  {
    id: 2,
    type: 'PROPOSAL_DOC',
    fileName: '02_제안서_v2.pdf',
    version: 2,
    pageCount: null,
    extractStatus: 'PENDING',
  },
];

// ---- 아래는 VITE_USE_MOCK=true일 때 api/document.ts가 서버 대신 부르는 함수 ----
const MOCK_DELAY_MS = 400; // 로딩 화면을 볼 수 있을 만큼만 기다림
const store = new Map<number, DocumentResponse[]>(); // 제안별 문서 목록 (새로 고침하면 처음 상태로)
let nextId = 100;

function wait<T>(value: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), MOCK_DELAY_MS));
}

function getStored(proposalId: number): DocumentResponse[] {
  return store.get(proposalId) ?? MOCK_DOCUMENTS_PARTIAL;
}

export function mockGetDocuments(proposalId: number): Promise<DocumentResponse[]> {
  return wait(getStored(proposalId));
}

// 같은 종류가 있으면 버전을 올려 바꾸고, 없으면 새로 넣음. 쪽수는 서버만 알 수 있어서 null
export function mockUploadDocument(
  proposalId: number,
  type: DocumentType,
  file: File,
): Promise<DocumentResponse> {
  // 올리기 실패를 눈으로 보려고: 파일 이름에 '실패'가 들어 있으면 서버가 거절한 것처럼 돌려줌
  if (file.name.includes('실패')) {
    return new Promise((_, reject) =>
      setTimeout(
        () =>
          reject(new Error('지원하지 않는 형식이에요. PPTX 또는 PDF로 저장해서 다시 올려 주세요.')),
        MOCK_DELAY_MS,
      ),
    );
  }
  const documents = getStored(proposalId);
  const previous = documents.find((document) => document.type === type);
  const uploaded: DocumentResponse = {
    id: nextId++,
    type,
    fileName: file.name,
    version: (previous?.version ?? 0) + 1,
    pageCount: null,
    extractStatus: 'PENDING', // 중간점검엔 추출이 없어서 올린 직후는 PENDING (쪽수도 null)
  };
  store.set(proposalId, [...documents.filter((document) => document.type !== type), uploaded]);
  return wait(uploaded);
}

export function mockDeleteDocument(proposalId: number, documentId: number): Promise<void> {
  const documents = getStored(proposalId);
  store.set(
    proposalId,
    documents.filter((document) => document.id !== documentId),
  );
  return wait(undefined);
}
