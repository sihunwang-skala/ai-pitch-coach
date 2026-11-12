// src/api/proposals.ts — 제안 API 함수
import { api } from '@/api/client';
import type { ProposalSummary } from '@/types/api';
import { MOCK_PROPOSALS } from '@/mocks/proposals';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// 내 제안 목록 - GET /api/proposals
export function getProposals(): Promise<ProposalSummary[]> {
  return USE_MOCK ? Promise.resolve(MOCK_PROPOSALS) : api<ProposalSummary[]>('/api/proposals');
}
