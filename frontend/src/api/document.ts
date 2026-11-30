// src/api/document.ts — 문서 목록·업로드·지우기 API 함수
import { api } from '@/api/client';
import { mockDeleteDocument, mockGetDocuments, mockUploadDocument } from '@/mocks/documents';
import type { DocumentResponse, DocumentType } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

export function getDocuments(proposalId: number): Promise<DocumentResponse[]> {
  if (USE_MOCK) return mockGetDocuments(proposalId);
  return api<DocumentResponse[]>(`/api/proposals/${proposalId}/documents`);
}

// 같은 종류를 다시 올리면 그 문서만 새 버전으로 바뀜
export function uploadDocument(
  proposalId: number,
  type: DocumentType,
  file: File,
): Promise<DocumentResponse> {
  if (USE_MOCK) return mockUploadDocument(proposalId, type, file);
  const form = new FormData();
  form.append('type', type);
  form.append('file', file);
  return api<DocumentResponse>(`/api/proposals/${proposalId}/documents`, {
    method: 'POST',
    body: form,
  });
}

// 잘못 올린 문서를 지움 (204). 지운 뒤 그 종류는 다시 '안 올림'이 됨
export function deleteDocument(proposalId: number, documentId: number): Promise<void> {
  if (USE_MOCK) return mockDeleteDocument(proposalId, documentId);
  return api<void>(`/api/proposals/${proposalId}/documents/${documentId}`, { method: 'DELETE' });
}
