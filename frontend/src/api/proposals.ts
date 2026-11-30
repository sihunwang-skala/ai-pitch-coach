// src/api/proposals.ts — 제안 API 함수
import { api } from '@/api/client';
import type {
  ProposalCreateRequest,
  ProposalCreateResponse,
  ProposalDetailResponse,
  ProposalHomeView,
  ProposalSummary,
  ProposalUpdateRequest,
} from '@/types/api';
import {
  MOCK_PROPOSALS,
  mockCreateProposal,
  mockDeleteProposal,
  mockGetProposal,
  mockUpdateProposal,
} from '@/mocks/proposals';
import { mockGetProposalHome } from '@/mocks/proposalHome';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// 내 제안 목록 - GET /api/proposals
export function getProposals(): Promise<ProposalSummary[]> {
  return USE_MOCK ? Promise.resolve([...MOCK_PROPOSALS]) : api<ProposalSummary[]>('/api/proposals');
}

// 새 제안 만들기 - POST /api/proposals
export function createProposal(body: ProposalCreateRequest): Promise<ProposalCreateResponse> {
  if (USE_MOCK) return mockCreateProposal(body);
  return api<ProposalCreateResponse>('/api/proposals', {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// 제안 상세 - GET /api/proposals/{id}
export function getProposal(proposalId: number): Promise<ProposalDetailResponse> {
  if (USE_MOCK) return mockGetProposal(proposalId);
  return api<ProposalDetailResponse>(`/api/proposals/${proposalId}`);
}

// 제안 고치기 - PATCH /api/proposals/{id} (응답 본문 없음)
export function updateProposal(proposalId: number, body: ProposalUpdateRequest): Promise<void> {
  if (USE_MOCK) return mockUpdateProposal(proposalId, body);
  return api<void>(`/api/proposals/${proposalId}`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  });
}

// 제안 삭제 - DELETE /api/proposals/{id} (응답 본문 없음)
export function deleteProposal(proposalId: number): Promise<void> {
  if (USE_MOCK) return mockDeleteProposal(proposalId);
  return api<void>(`/api/proposals/${proposalId}`, {
    method: 'DELETE',
  });
}

// 제안 홈 - GET /api/proposals/{id}/home (준비 단계 · 끝난 회차 숫자 · 이어서 할 일)
export function getProposalHome(proposalId: number): Promise<ProposalHomeView> {
  if (USE_MOCK) return mockGetProposalHome(proposalId);
  return api<ProposalHomeView>(`/api/proposals/${proposalId}/home`);
}
