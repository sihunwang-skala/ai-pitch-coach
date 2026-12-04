// 메인 목록 화면 개발용 가짜 데이터 — 백엔드 GET /api/proposals 응답과 같은 모양
import type {
  ProposalCreateRequest,
  ProposalCreateResponse,
  ProposalDetailResponse,
  ProposalSummary,
} from '@/types/api';

export const MOCK_PROPOSALS: ProposalSummary[] = [
  {
    id: 1,
    title: '2026 하반기 신사업 제안',
    clientName: 'SKT',
    presentationDate: '2026-11-28',
    currentStep: 4,
    scriptImported: true,
    qaPracticed: true,
    status: 'IN_PROGRESS',
    latestScore: 73,
    supplementCount: null,
    lastWorkedAt: '2026-11-05T14:20:00',
  },
  {
    id: 2,
    title: 'SKT 고객센터 AI 고도화 제안',
    clientName: 'SKT',
    presentationDate: '2026-12-12',
    currentStep: 3,
    scriptImported: false,
    qaPracticed: false,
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
    currentStep: 4,
    scriptImported: true,
    qaPracticed: false,
    status: 'COMPLETED',
    latestScore: 78,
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
    scriptImported: false,
    qaPracticed: false,
    status: 'IN_PROGRESS',
    latestScore: null,
    supplementCount: null,
    lastWorkedAt: '2026-11-11T01:01:00',
  },
];

// 새 제안 만들기 흉내 — 목록에 1단계 제안을 하나 더함 (새로고침하면 사라짐)
export function mockCreateProposal(body: ProposalCreateRequest): Promise<ProposalCreateResponse> {
  const id = Math.max(0, ...MOCK_PROPOSALS.map((item) => item.id)) + 1;
  MOCK_PROPOSALS.push({
    id,
    title: body.title,
    clientName: body.clientName,
    presentationDate: body.presentationDate,
    currentStep: 1,
    scriptImported: false,
    qaPracticed: false,
    status: 'IN_PROGRESS',
    latestScore: null,
    supplementCount: null,
    lastWorkedAt: new Date().toISOString(),
  });
  MOCK_EXTRAS.set(id, {
    proposalDueDate: body.proposalDueDate,
    presentationMinutes: body.presentationMinutes,
    qaMinutes: body.qaMinutes,
    presentationStrategy: body.presentationStrategy,
  });
  return Promise.resolve({ id });
}

// 목록(ProposalSummary)에는 없고 상세에만 있는 칸. 없는 제안은 아래 기본값으로 봄
type MockExtra = Pick<
  ProposalCreateRequest,
  'proposalDueDate' | 'presentationMinutes' | 'qaMinutes' | 'presentationStrategy'
>;
const MOCK_EXTRAS = new Map<number, MockExtra>();
const DEFAULT_EXTRA: MockExtra = {
  proposalDueDate: null,
  presentationMinutes: 20,
  qaMinutes: 10,
  presentationStrategy: null,
};

// 제안 상세 흉내 — 없는 번호면 실패
export function mockGetProposal(id: number): Promise<ProposalDetailResponse> {
  const summary = MOCK_PROPOSALS.find((item) => item.id === id);
  if (summary === undefined) return Promise.reject(new Error('제안을 찾을 수 없어요'));
  return Promise.resolve({
    id,
    title: summary.title,
    clientName: summary.clientName,
    presentationDate: summary.presentationDate,
    ...(MOCK_EXTRAS.get(id) ?? DEFAULT_EXTRA),
    currentStep: summary.currentStep,
    status: summary.status,
    engineProjectId: null,
    latestAttemptId: null, // 백엔드가 아직 늘 null을 줌 (회차는 회차 목록으로 봄)
    createdAt: summary.lastWorkedAt,
    updatedAt: summary.lastWorkedAt,
  });
}

// 제안 고치기 흉내 — 목록의 그 제안을 바꿈 (새로고침하면 되돌아감)
export function mockUpdateProposal(id: number, body: ProposalCreateRequest): Promise<void> {
  const index = MOCK_PROPOSALS.findIndex((item) => item.id === id);
  if (index === -1) return Promise.reject(new Error('제안을 찾을 수 없어요'));
  MOCK_PROPOSALS[index] = {
    ...MOCK_PROPOSALS[index],
    title: body.title,
    clientName: body.clientName,
    presentationDate: body.presentationDate,
    lastWorkedAt: new Date().toISOString(),
  };
  MOCK_EXTRAS.set(id, {
    proposalDueDate: body.proposalDueDate,
    presentationMinutes: body.presentationMinutes,
    qaMinutes: body.qaMinutes,
    presentationStrategy: body.presentationStrategy,
  });
  return Promise.resolve();
}

// 제안 삭제 흉내 — 목록에서 뺌 (새로고침하면 되돌아감)
export function mockDeleteProposal(id: number): Promise<void> {
  const index = MOCK_PROPOSALS.findIndex((item) => item.id === id);
  if (index !== -1) MOCK_PROPOSALS.splice(index, 1);
  MOCK_EXTRAS.delete(id);
  return Promise.resolve();
}
