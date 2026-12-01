// src/api/qa.ts — 질의응답 음성 연습 접속권 API 함수
// 화면에는 음성 서버의 공용 토큰을 줄 수 없어서, 백엔드가 음성 서버에서 일회용 접속권(120초, 한 번)을 받아 넘겨 줌
// 백엔드 #157 QaTicketController. 오류는 서버 문장을 그대로 보여 줌:
//  409 QA_TALK_NOT_READY(분석이 끝난 회차 없음) · 409 QA_NEEDS_PROPOSAL(제안서 필요) · 503 QA_UNAVAILABLE(Q&A 서버 안 닿음)
// 처음 부를 때 Q&A가 발표를 모르면 백엔드가 리포트로 발표를 만들어서 몇 초 걸릴 수 있음 (화면은 그동안 START를 들고 기다림)
import { api } from '@/api/client';

export interface QaTicket {
  ticket: string;
  expiresIn: number; // 초
}

// 제안 단위로 받음: 백엔드가 마지막으로 분석이 끝난 회차의 발표(talk_id)를 골라 접속권을 받음
export function getQaTicket(proposalId: number): Promise<QaTicket> {
  return api<QaTicket>(`/api/proposals/${proposalId}/qa/ticket`, { method: 'POST' });
}
