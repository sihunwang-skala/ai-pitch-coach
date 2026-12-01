// src/api/keyMessages.ts — 자료 올리기 '핵심 키워드' 불러오기·저장·AI 추천 API 함수
import { api } from '@/api/client';
import {
  mockGetKeyMessages,
  mockSuggestKeyMessages,
  mockUpdateKeyMessages,
} from '@/mocks/keyMessages';
import type { KeyMessage, KeyMessageSuggestion, KeyMessagesUpdateRequest } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// 핵심 키워드 목록. 없으면 []
export function getKeyMessages(proposalId: number): Promise<KeyMessage[]> {
  if (USE_MOCK) return mockGetKeyMessages(proposalId);
  return api<KeyMessage[]>(`/api/proposals/${proposalId}/key-messages`);
}

// 목록 전체를 messages로 바꾸고, 저장된 목록을 돌려받음
export function updateKeyMessages(
  proposalId: number,
  messages: KeyMessagesUpdateRequest['messages'],
): Promise<KeyMessage[]> {
  const body: KeyMessagesUpdateRequest = { messages };
  if (USE_MOCK) return mockUpdateKeyMessages(proposalId, body);
  return api<KeyMessage[]>(`/api/proposals/${proposalId}/key-messages`, {
    method: 'PUT',
    body: JSON.stringify(body),
  });
}

// AI가 자료에서 뽑은 키워드 후보 (저장 안 됨). 오래 걸릴 수 있음 (최대 2분)
export function suggestKeyMessages(proposalId: number): Promise<KeyMessageSuggestion[]> {
  if (USE_MOCK) return mockSuggestKeyMessages();
  return api<KeyMessageSuggestion[]>(`/api/proposals/${proposalId}/key-messages/auto`, {
    method: 'POST',
  });
}
