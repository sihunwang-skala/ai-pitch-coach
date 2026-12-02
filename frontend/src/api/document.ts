// src/api/document.ts — 문서 목록·업로드·지우기 API 함수
import { ApiError, api } from '@/api/client';
import { mockDeleteDocument, mockGetDocuments, mockUploadDocument } from '@/mocks/documents';
import type { DocumentResponse, DocumentType, DocumentUploadResponse } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

const PUT_FAILED = '파일을 올리지 못했어요. 다시 시도해 주세요';

export function getDocuments(proposalId: number): Promise<DocumentResponse[]> {
  if (USE_MOCK) return mockGetDocuments(proposalId);
  return api<DocumentResponse[]>(`/api/proposals/${proposalId}/documents`);
}

// 문서 올리기 — 파일은 백엔드를 거치지 않고 저장소(S3)로 바로 감 (영상 올리기와 같은 방식, 12/1)
// 1) 업로드 주소 받기 → 2) 받은 주소로 파일 PUT → 3) 업로드 완료 (서버가 저장소에서 확인하고 쪽 수를 셈)
// 같은 종류를 다시 올리면 그 문서만 새 버전으로 바뀜. 실패하면 서버 문장을 담은 ApiError
export async function uploadDocument(
  proposalId: number,
  type: DocumentType,
  file: File,
): Promise<DocumentResponse> {
  if (USE_MOCK) return mockUploadDocument(proposalId, type, file);
  const base = `/api/proposals/${proposalId}/documents`;
  const upload = await api<DocumentUploadResponse>(`${base}/uploads`, {
    method: 'POST',
    body: JSON.stringify({ type, fileName: file.name, sizeBytes: file.size }),
  });
  await putFile(upload, file);
  return api<DocumentResponse>(`${base}/complete`, {
    method: 'POST',
    body: JSON.stringify({ type, fileName: file.name, uploadKey: upload.uploadKey }),
  });
}

// 받은 주소로 파일을 본문 그대로 PUT. 받은 headers를 하나도 빼지 않고 넣음 — 하나라도 다르면 S3가 서명이 안 맞는다고 거절함
async function putFile(upload: DocumentUploadResponse, file: File): Promise<void> {
  let res: Response;
  try {
    res = await fetch(upload.uploadUrl, { method: 'PUT', headers: upload.headers, body: file });
  } catch {
    throw new ApiError(0, 'S3_UPLOAD_FAILED', PUT_FAILED); // 연결이 끊김 등 요청 자체가 실패
  }
  if (!res.ok) throw new ApiError(res.status, 'S3_UPLOAD_FAILED', PUT_FAILED);
}

// 잘못 올린 문서를 지움 (204). 지운 뒤 그 종류는 다시 '안 올림'이 됨
export function deleteDocument(proposalId: number, documentId: number): Promise<void> {
  if (USE_MOCK) return mockDeleteDocument(proposalId, documentId);
  return api<void>(`/api/proposals/${proposalId}/documents/${documentId}`, { method: 'DELETE' });
}
