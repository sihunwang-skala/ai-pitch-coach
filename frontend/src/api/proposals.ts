// src/api/proposals.ts — 제안 API 함수
import type { ProposalSummary } from "@/types/api";
import { MOCK_PROPOSALS } from "@/mocks/proposals";

// 내 제안 목록 - GET /api/proposals
export function getProposals(): Promise<ProposalSummary[]> {
    // 백엔드 준비되면 이 줄로 교체: return api<ProposalSummary[]>('/api/proposals');
    return Promise.resolve(MOCK_PROPOSALS);
}