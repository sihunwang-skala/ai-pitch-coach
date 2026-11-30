// 자료 올리기 '핵심 키워드' 개발용 가짜 데이터 — GET·PUT /api/proposals/{proposalId}/key-messages와 같은 모양 (피그마 예시 값)
// 메모리에만 들고 있어서 새로고침하면 처음 값으로 돌아감
import type { KeyMessage, KeyMessagesUpdateRequest } from '@/types/api';

function auto(id: number, text: string): KeyMessage {
  return { id, text, slide: null, quote: null, why: null, source: 'AUTO' };
}

let byProposal: Record<number, KeyMessage[]> = {
  1: [
    {
      id: 1,
      text: '전담 PM 배정으로 일정 위험 관리',
      slide: null,
      quote: null,
      why: null,
      source: 'USER',
    },
    auto(2, '클라우드 전환으로 TCO 30% 절감'),
    auto(3, '무중단 전환으로 서비스 공백 없는 이관'),
    auto(4, '보안 인증(ISMS-P) 확보로 공공 보안 요건 충족'),
    auto(5, '24시간 관제로 장애 대응 시간 단축'),
  ],
};
let nextId = 6;

export function mockGetKeyMessages(proposalId: number): Promise<KeyMessage[]> {
  return Promise.resolve(byProposal[proposalId] ?? []);
}

// 서버처럼 목록을 통째로 바꿈. 글이 그대로인 줄은 추천/직접 추가를 지키고, 새 글은 직접 추가(USER)
export function mockUpdateKeyMessages(
  proposalId: number,
  body: KeyMessagesUpdateRequest,
): Promise<KeyMessage[]> {
  const before = byProposal[proposalId] ?? [];
  const saved = body.messages.map((item) => {
    const text = item.text.trim();
    const same = before.find((message) => message.text === text);
    const message: KeyMessage = {
      id: nextId,
      text,
      slide: item.slide,
      quote: same?.quote ?? null,
      why: same?.why ?? null,
      source: same?.source ?? 'USER',
    };
    nextId += 1;
    return message;
  });
  byProposal = { ...byProposal, [proposalId]: saved };
  return new Promise((resolve) => setTimeout(() => resolve(saved), 300));
}
