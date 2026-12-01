// 자료 올리기 '핵심 키워드' 개발용 가짜 데이터 — GET·PUT /api/proposals/{proposalId}/key-messages와 같은 모양 (피그마 예시 값)
// 메모리에만 들고 있어서 새로고침하면 처음 값으로 돌아감
import type { KeyMessage, KeyMessageSuggestion, KeyMessagesUpdateRequest } from '@/types/api';

function auto(id: number, text: string, slide: number): KeyMessage {
  return { id, text, source: 'AUTO', why: `${slide}장에서 강조한 내용이에요`, slide };
}

let byProposal: Record<number, KeyMessage[]> = {
  1: [
    { id: 1, text: '전담 PM 배정으로 일정 위험 관리', source: 'USER', why: null, slide: null },
    auto(2, '클라우드 전환으로 TCO 30% 절감', 4),
    auto(3, '무중단 전환으로 서비스 공백 없는 이관', 7),
    auto(4, '보안 인증(ISMS-P) 확보로 공공 보안 요건 충족', 9),
    auto(5, '24시간 관제로 장애 대응 시간 단축', 11),
  ],
};
let nextId = 6;

export function mockGetKeyMessages(proposalId: number): Promise<KeyMessage[]> {
  return Promise.resolve(byProposal[proposalId] ?? []);
}

// 서버처럼 목록을 통째로 바꾸고 새 id를 붙여 돌려줌 (출처·근거·장은 보낸 값 그대로)
export function mockUpdateKeyMessages(
  proposalId: number,
  body: KeyMessagesUpdateRequest,
): Promise<KeyMessage[]> {
  const saved = body.messages.map((item) => {
    const why = item.why === null || item.why.trim() === '' ? null : item.why.trim();
    const message: KeyMessage = { ...item, id: nextId, text: item.text.trim(), why };
    nextId += 1;
    return message;
  });
  byProposal = { ...byProposal, [proposalId]: saved };
  return new Promise((resolve) => setTimeout(() => resolve(saved), 300));
}

// POST …/key-messages/auto처럼 후보만 돌려줌 (저장은 안 함). 엔진이 오래 걸리는 것을 흉내 내려고 조금 기다림
export function mockSuggestKeyMessages(): Promise<KeyMessageSuggestion[]> {
  const suggestions: KeyMessageSuggestion[] = [
    { text: '클라우드 전환으로 TCO 30% 절감', why: '4장에서 강조한 내용이에요', slide: 4 },
    { text: '무중단 전환으로 서비스 공백 없는 이관', why: '7장에서 강조한 내용이에요', slide: 7 },
    {
      text: '보안 인증(ISMS-P) 확보로 공공 보안 요건 충족',
      why: '9장에서 강조한 내용이에요',
      slide: 9,
    },
    { text: '24시간 관제로 장애 대응 시간 단축', why: '11장에서 강조한 내용이에요', slide: 11 },
  ];
  return new Promise((resolve) => setTimeout(() => resolve(suggestions), 1500));
}
