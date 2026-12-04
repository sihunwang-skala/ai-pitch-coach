// 문장별 사전 코칭 개발용 가짜 데이터 — GET·PUT /api/proposals/{proposalId}/messages/{messageId}/coaching-plan과 같은 모양 (작업 명세 C9)
// 메시지 M1…은 스크립트 키워드(mocks/script.ts)와 같은 순서. 그 장의 대본 글이 바뀌면 판본(revision)이 바뀌어
// 전에 고른 것은 사라지고(다시 골라야 함), 옛 판본으로 저장하면 409 — 실제 서버의 '자료·대본이 바뀜'과 같은 흐름
import { ApiError } from '@/api/client';
import type { CoachingCandidate, CoachingPlanUpdateRequest, CoachingPlanView } from '@/types/api';
import { MOCK_KEYWORD_TEXTS, mockCoachingSlideNo, mockSlideText } from './script';

interface MockSuggestion {
  sourceQuote: string;
  scriptQuote?: string; // 글이 대본에 그대로 없는 메시지의 대사 (엔진이 고른 문장)
  candidates: CoachingCandidate[];
}

// 키워드 글 → 그 장의 근거와 후보. 없는 키워드는 근거가 없어서 후보 []
const SUGGESTIONS: Record<string, MockSuggestion> = {
  '무중단 전환': {
    sourceQuote: '전환 당일에도 업무가 중단되지 않도록 무중단 전환 절차를 적용한다 (제안서 4.2)',
    candidates: [
      {
        kind: 'PAUSE',
        instruction: '"서비스 중단일 텐데요"와 "저희는 무중단 전환" 사이에서 한 박자 쉬기',
        anchorText: '저희는 무중단 전환 절차를 적용해',
      },
    ],
  },
  // 대본에 글자 그대로 없는 메시지 — 엔진이 정한 11장에 뜸 (백엔드 #378 coachingSlideNo)
  '전 구간 데이터 암호화': {
    sourceQuote: '전송·저장 전 구간의 데이터를 암호화한다 (제안서 5.1)',
    scriptQuote: '데이터는 전송 구간과 저장 구간 모두 암호화합니다.',
    candidates: [
      {
        kind: 'PAUSE',
        instruction: '"전송 구간과 저장 구간" 뒤에서 한 박자 쉬기',
        anchorText: '모두 암호화합니다',
      },
    ],
  },
  'TCO 30% 절감': {
    sourceQuote: '5년 총소유비용(TCO)을 현행 대비 30% 이상 절감 (제안요청서 2.1)',
    candidates: [
      {
        kind: 'PAUSE',
        instruction: '"클라우드 전환으로"와 "TCO 30% 절감" 사이에서 한 박자 쉬기',
        anchorText: 'TCO 30% 절감을 목표로 합니다',
      },
      {
        kind: 'VOLUME',
        instruction: '이 문장을 주변 설명보다 조금 크게 말해 보세요.',
        anchorText: '저희는 클라우드 전환으로 TCO 30% 절감을 목표로 합니다.',
      },
    ],
  },
};

// 고른 것: '제안-메시지' → { 판본, 고른 종류 }
const selections = new Map<string, { revision: string; kind: CoachingCandidate['kind'] }>();

// 엔진 ID → 키워드 글 (mocks/script.ts의 messageId 예시와 같은 규칙: M2, M4, M5…)
function messageText(messageId: string): string | null {
  const n = Number(messageId.replace(/^M/, ''));
  const index = n <= 2 ? n - 1 : n - 2;
  return index >= 1 ? (MOCK_KEYWORD_TEXTS[index] ?? null) : null;
}

// 판본 = 그 장 번호 + 대본 글 (글이 바뀌면 판본이 바뀜)
function revisionOf(slideNo: number | null, text: string | null): string {
  let hash = 0;
  for (const char of text ?? '') hash = (hash * 31 + char.charCodeAt(0)) | 0;
  return `mock-${slideNo ?? 0}-${(hash >>> 0).toString(16)}`;
}

function view(proposalId: number, messageId: string): CoachingPlanView {
  const text = messageText(messageId);
  const slideNo = text === null ? null : mockCoachingSlideNo(proposalId, text);
  const slideText = slideNo === null ? null : mockSlideText(proposalId, slideNo);
  const revision = revisionOf(slideNo, slideText);
  const suggestion = text === null || slideNo === null ? undefined : SUGGESTIONS[text];
  const candidates = suggestion?.candidates ?? [];
  const stored = selections.get(`${proposalId}-${messageId}`);
  // 판본이 바뀌었으면 전에 고른 것은 보여 주지 않음 (다시 골라야 함)
  const selected =
    stored === undefined || stored.revision !== revision
      ? null
      : (candidates.find((candidate) => candidate.kind === stored.kind) ?? null);
  const scriptQuote =
    slideText === null || text === null
      ? null
      : (slideText.split(/(?<=[.?!])\s+/).find((sentence) => sentence.includes(text)) ??
        suggestion?.scriptQuote ??
        null);
  return {
    revision,
    slideNo,
    sourceQuote: suggestion?.sourceQuote ?? null,
    scriptQuote,
    candidates,
    selected,
  };
}

function delay<T>(value: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), 300));
}

export function mockGetCoachingPlan(
  proposalId: number,
  messageId: string,
): Promise<CoachingPlanView> {
  return delay(view(proposalId, messageId));
}

export function mockSaveCoachingPlan(
  proposalId: number,
  messageId: string,
  body: CoachingPlanUpdateRequest,
): Promise<CoachingPlanView> {
  const current = view(proposalId, messageId);
  if (body.revision !== current.revision) {
    return Promise.reject(
      new ApiError(409, null, '자료나 대본이 바뀌었어요. 추천을 다시 보고 새로 골라 주세요'),
    );
  }
  const key = `${proposalId}-${messageId}`;
  if (body.kind === null) {
    selections.delete(key);
  } else {
    if (!current.candidates.some((candidate) => candidate.kind === body.kind)) {
      return Promise.reject(
        new ApiError(400, 'INVALID_INPUT', '이 판본에서 추천한 행동이 아니에요'),
      );
    }
    selections.set(key, { revision: body.revision, kind: body.kind });
  }
  return delay(view(proposalId, messageId));
}
