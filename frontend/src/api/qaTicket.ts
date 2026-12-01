// src/api/qaTicket.ts — 질의응답 연습 음성 서버의 일회용 접속권 받기 (백엔드 PR 157)
import { api } from '@/api/client';
import type { QaTicketResponse } from '@/types/api';

// 한 번만 쓸 수 있어서 연결할 때마다 새로 받음. 처음에는 몇 초 걸릴 수 있음
export function requestQaTicket(proposalId: number): Promise<QaTicketResponse> {
  return api<QaTicketResponse>(`/api/proposals/${proposalId}/qa/ticket`, { method: 'POST' });
}
