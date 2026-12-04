// src/api/script.ts — 발표 스크립트 불러오기·저장·AI로 고치기 API 함수 (모양은 types/api.ts의 '발표 스크립트')
// ※ 백엔드에 아직 없는 API. 지금은 가짜 데이터 모드(VITE_USE_MOCK=true)에서만 동작
import {
  mockDeleteScriptImport,
  mockGetScript,
  mockImportScript,
  mockRewriteScriptSlide,
  mockUpdateScriptSlide,
} from '@/mocks/script';
import type {
  ScriptImportResult,
  ScriptRewriteMode,
  ScriptRewriteRequest,
  ScriptRewriteResult,
  ScriptSlideUpdateRequest,
  ScriptView,
} from '@/types/api';
import { api } from './client';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// 장마다의 스크립트와 키워드. 발표 자료를 올리기 전이면 slides가 빈 배열
export function getScript(proposalId: number): Promise<ScriptView> {
  if (USE_MOCK) return mockGetScript(proposalId);
  return api<ScriptView>(`/api/proposals/${proposalId}/script`);
}

export function syncScript(proposalId: number): Promise<ScriptView> {
  if (USE_MOCK) return mockGetScript(proposalId);
  return api<ScriptView>(`/api/proposals/${proposalId}/script/sync`, { method: 'POST' });
}

// 한 장의 글을 text로 바꾸고, 바뀐 화면 전체 값을 돌려받음
export function updateScriptSlide(
  proposalId: number,
  slideNo: number,
  text: string,
): Promise<ScriptView> {
  const body: ScriptSlideUpdateRequest = { text };
  if (USE_MOCK) return mockUpdateScriptSlide(proposalId, slideNo, body);
  return api<ScriptView>(`/api/proposals/${proposalId}/script/slides/${slideNo}`, {
    method: 'PUT',
    body: JSON.stringify(body),
  });
}

// AI가 그 장의 글을 고쳐서 돌려줌 (저장은 하지 않음 → 받은 글을 updateScriptSlide로 저장해야 남음)
export function rewriteScriptSlide(
  proposalId: number,
  slideNo: number,
  mode: ScriptRewriteMode,
): Promise<ScriptRewriteResult> {
  const body: ScriptRewriteRequest = { mode: mode };
  if (USE_MOCK) return mockRewriteScriptSlide(proposalId, slideNo, body);
  return api<ScriptRewriteResult>(`/api/proposals/${proposalId}/script/slides/${slideNo}/rewrite`, {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// 발표 대본 파일의 글을 장마다 나눠 스크립트에 넣음 (파일은 저장하지 않음)
export function importScript(proposalId: number, file: File): Promise<ScriptImportResult> {
  if (USE_MOCK) return mockImportScript(proposalId, file);
  const body = new FormData();
  body.append('file', file);
  return api<ScriptImportResult>(`/api/proposals/${proposalId}/script/import`, {
    method: 'POST',
    body,
  });
}

// 올린 발표 대본 지우기 — 대본 기록을 지우고 모든 장의 스크립트 글을 비움 (되돌릴 수 없음)
export function deleteScriptImport(proposalId: number): Promise<void> {
  if (USE_MOCK) return mockDeleteScriptImport(proposalId);
  return api<void>(`/api/proposals/${proposalId}/script/import`, { method: 'DELETE' });
}
