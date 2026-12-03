// src/api/qa.ts — 질의응답 음성 연습 접속권 API 함수
// 화면에는 음성 서버의 공용 토큰을 줄 수 없어서, 백엔드가 음성 서버에서 일회용 접속권(120초, 한 번)을 받아 넘겨 줌
// 백엔드 #157 QaTicketController. 오류는 서버 문장을 그대로 보여 줌:
//  409 QA_TALK_NOT_READY(분석이 끝난 회차도 없고, 분석 중인데 발표 대본도 없음) · 409 QA_NEEDS_PROPOSAL(제안서 필요) · 503 QA_UNAVAILABLE(Q&A 서버 안 닿음)
// 처음 부를 때 Q&A가 발표를 모르면 백엔드가 리포트로 발표를 만들어서 몇 초 걸릴 수 있음 (화면은 그동안 START를 들고 기다림)
import { api } from '@/api/client';
import type { QaReportTarget } from '@/lib/qaReportTarget';
import {
  mockGetQaReport,
  mockGetQaReportHistory,
  mockGetSavedQaReport,
  mockNextQaRound,
} from '@/mocks/qaReport';
import { mockGetQaReportStatus } from '@/mocks/qaSession';
import type {
  QaComingBack,
  QaNextRoundRequest,
  QaReportHistoryItem,
  QaReportResponse,
} from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

export interface QaTicket {
  ticket: string;
  expiresIn: number; // 초
}

// 제안 단위로 받음: 백엔드가 마지막으로 분석이 끝난 회차의 발표(talk_id)를 골라 접속권을 받음
export function getQaTicket(proposalId: number): Promise<QaTicket> {
  return api<QaTicket>(`/api/proposals/${proposalId}/qa/ticket`, {
    method: 'POST',
    headers: { 'X-External-AI-Consent': 'true' },
  });
}

// 질의응답 리포트 (마지막 연습). 백엔드 #193: Q&A 서버에서 받아 저장하고, 서버가 잊었으면 저장해 둔 마지막 리포트를 줌
export function getQaReport(
  proposalId: number,
  target?: QaReportTarget,
): Promise<QaReportResponse> {
  if (USE_MOCK) return mockGetQaReport(proposalId, target);
  const suffix = target
    ? `/talks/${encodeURIComponent(target.talkId)}/practices/${target.practice}`
    : '';
  return api<QaReportResponse>(`/api/proposals/${proposalId}/qa/report${suffix}`);
}

// 리포트 탭의 연습 고르기: 저장해 둔 연습 리포트들 (최근 것부터)
export function getQaReportHistory(proposalId: number): Promise<QaReportHistoryItem[]> {
  if (USE_MOCK) return mockGetQaReportHistory(proposalId);
  return api<QaReportHistoryItem[]>(`/api/proposals/${proposalId}/qa/report/history`);
}

// 고른 지난 연습의 리포트 (저장해 둔 것, 늘 READY). 404 QA_REPORT_NOT_FOUND: 다른 제안의 번호이거나 없는 번호
export function getSavedQaReport(proposalId: number, reportId: number): Promise<QaReportResponse> {
  if (USE_MOCK) return mockGetSavedQaReport(proposalId, reportId);
  return api<QaReportResponse>(`/api/proposals/${proposalId}/qa/report/saved/${reportId}`);
}

// 리포트의 + 버튼: 다음 연습에 질문 넣기·빼기 → 바뀐 '다음에 나오는 질문'
// 409 QA_TALK_GONE: Q&A 서버가 다시 켜져 이 연습을 잊음 (질의응답 연습을 한 번 더 시작하면 다시 고를 수 있음)
export function nextQaRound(proposalId: number, body: QaNextRoundRequest): Promise<QaComingBack> {
  if (USE_MOCK) return mockNextQaRound(proposalId, body);
  return api<QaComingBack>(`/api/proposals/${proposalId}/qa/report/next-round`, {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// 질의응답 리포트의 상태만 — 첫 연습인지(끝난 연습이 없는지) 볼 때 씀 (질의응답 연습 화면, #202 인서 님)
// READY(리포트 있음) · GRADING(채점 중) · FAILED(리포트를 못 만듦) · NONE(끝난 연습이 아직 없음)
// 가짜 데이터는 따로 둠: 리포트 가짜 데이터는 부를 때마다 채점 중 → 다 만듦으로 넘어가서, 상태만 볼 때 쓰면 리포트 화면이 바뀜
export async function getQaReportStatus(proposalId: number): Promise<string> {
  if (USE_MOCK) return mockGetQaReportStatus();
  return (await getQaReport(proposalId)).status;
}
