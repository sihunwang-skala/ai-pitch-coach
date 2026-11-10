// 메인 목록 화면 개발용 가짜 데이터 — 백엔드 GET /api/proposals 응답과 같은 모양
import type { ProposalSummary } from '@/types/api';

export const MOCK_PROPOSALS: ProposalSummary[] = [
  {
    id: 1,
    title: '2026 하반기 신사업 제안',
    clientName: 'SKT',
    presentationDate: '2026-11-28',
    currentStep: 4,
    status: 'IN_PROGRESS',
    latestScore: 3.9,
    supplementCount: null,
    lastWorkedAt: '2026-11-05T14:20:00',
  },
  {
    id: 2,
    title: 'SKT 고객센터 AI 고도화 제안',
    clientName: 'SKT',
    presentationDate: '2026-12-12',
    currentStep: 2,
    status: 'IN_PROGRESS',
    latestScore: null,
    supplementCount: null,
    lastWorkedAt: '2026-11-04T09:12:00',
  },
  {
    id: 3,
    title: 'B2B 상담 자동화 제안',
    clientName: '가상 고객사',
    presentationDate: '2026-10-30',
    currentStep: 6,
    status: 'COMPLETED',
    latestScore: 4.1,
    supplementCount: null,
    lastWorkedAt: '2026-10-30T09:12:00',
  },
  //화면이 null을 잘 처리하는지 볼 카드: 제목만 입력하고 막 만든 제안
  {
    id: 4,
    title: '치이카와 귀엽다',
    clientName: null,
    presentationDate: null,
    currentStep: 1,
    status: 'IN_PROGRESS',
    latestScore: null,
    supplementCount: null,
    lastWorkedAt: '2026-11-11T01:01:00',
  },
];
