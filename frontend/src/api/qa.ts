// src/api/qa.ts — 질의응답 음성 연습 접속권 API 함수
// 화면에는 음성 서버의 공용 토큰을 줄 수 없어서, 백엔드가 음성 서버에서 일회용 접속권(120초, 한 번)을 받아 넘겨 줌
// 백엔드 #157 QaTicketController. 오류는 서버 문장을 그대로 보여 줌:
//  409 QA_TALK_NOT_READY(분석이 끝난 회차 없음) · 409 QA_NEEDS_PROPOSAL(제안서 필요) · 503 QA_UNAVAILABLE(Q&A 서버 안 닿음)
// 처음 부를 때 Q&A가 발표를 모르면 백엔드가 리포트로 발표를 만들어서 몇 초 걸릴 수 있음 (화면은 그동안 START를 들고 기다림)
import { api } from '@/api/client';
import { mockGetQaReportStatus } from '@/mocks/qaSession';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

export interface QaTicket {
  ticket: string;
  expiresIn: number; // 초
}

// 제안 단위로 받음: 백엔드가 마지막으로 분석이 끝난 회차의 발표(talk_id)를 골라 접속권을 받음
export function getQaTicket(proposalId: number): Promise<QaTicket> {
  return api<QaTicket>(`/api/proposals/${proposalId}/qa/ticket`, { method: 'POST' });
}

// 질의응답 리포트의 상태만 받음 — 첫 연습인지(끝난 연습이 없는지) 볼 때 씀 (백엔드 QaReportController)
// READY(리포트 있음) · GRADING(채점 중) · FAILED(리포트를 못 만듦) · NONE(끝난 연습이 아직 없음)
// 리포트 화면(#199)의 getQaReport가 들어오면 그걸로 바꿔도 됨
export async function getQaReportStatus(proposalId: number): Promise<string> {
  if (USE_MOCK) return mockGetQaReportStatus();
  const res = await api<{ status: string }>(`/api/proposals/${proposalId}/qa/report`);
  return res.status;
}
