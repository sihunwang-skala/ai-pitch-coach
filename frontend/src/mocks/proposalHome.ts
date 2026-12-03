// src/mocks/proposalHome.ts — 제안 홈 응답 예시 (VITE_USE_MOCK=true일 때만)
// 1~3번 제안은 끝난 회차 3개(회차 목록 예시와 같은 번호), 그 밖(새로 만든 제안)은 아무것도 안 한 상태
import type { ProposalHomeView } from '@/types/api';

const STARTED: ProposalHomeView = {
  presentationMinutes: 15,
  slidePageCount: 18,
  slidesUploaded: true,
  scriptImported: true,
  analyzing: false,
  qaPracticed: false,
  attempts: [
    {
      attemptId: 1,
      attemptNo: 1,
      durationSec: 1120,
      messagesDelivered: 3,
      messagesTotal: 5,
      fillerCount: 21,
      fillerInRange: false,
    },
    {
      attemptId: 2,
      attemptNo: 2,
      durationSec: 1025,
      messagesDelivered: 4,
      messagesTotal: 5,
      fillerCount: 17,
      fillerInRange: false,
    },
    {
      attemptId: 3,
      attemptNo: 3,
      durationSec: 980,
      messagesDelivered: 4,
      messagesTotal: 5,
      fillerCount: 9,
      fillerInRange: true,
    },
  ],
  todos: [
    {
      title: '‘보안 인증(ISMS-P) 확보’ 꼭 말하기',
      text: '지난 리허설에서 빠뜨린 메시지예요.',
      action: '리허설 시작',
      target: 'REHEARSAL',
    },
    {
      title: '15분 안에 끝내기',
      text: '지난 리허설은 제한보다 1분 20초 길었어요.',
      action: '리허설 시작',
      target: 'REHEARSAL',
    },
    {
      title: '질의응답 연습',
      text: '발표 내용으로 예상 질문에 답해 봐요.',
      action: '연습 시작',
      target: 'QA',
    },
  ],
};

const FRESH: ProposalHomeView = {
  presentationMinutes: 15,
  slidePageCount: null,
  slidesUploaded: false,
  scriptImported: false,
  analyzing: false,
  qaPracticed: false,
  attempts: [],
  todos: [
    {
      title: '발표 자료 올리기',
      text: '슬라이드를 올리면 장별 시간과 빠뜨린 메시지를 볼 수 있어요.',
      action: '자료 올리기',
      target: 'DOCUMENTS',
    },
    {
      title: '첫 리허설 하기',
      text: '한 번 발표해 보면 무엇을 고칠지 알려 드려요.',
      action: '리허설 시작',
      target: 'REHEARSAL',
    },
  ],
};

export function mockGetProposalHome(proposalId: number): Promise<ProposalHomeView> {
  const home = proposalId <= 3 ? STARTED : FRESH;
  return new Promise((resolve) => setTimeout(() => resolve(structuredClone(home)), 200));
}
