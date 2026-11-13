// src/api/compare.ts — 회차 비교 API 함수
import { api } from '@/api/client';
import { mockGetCompare } from '@/mocks/compare';
import type { CompareView } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

export function getCompare(proposalId: number): Promise<CompareView> {
  if (USE_MOCK) return mockGetCompare(proposalId);
  return api<CompareView>(`/api/proposals/${proposalId}/compare`);
}
