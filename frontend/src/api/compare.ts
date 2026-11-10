// src/api/compare.ts — 회차 비교 API 함수
import { api } from '@/api/client';
import type { CompareView } from '@/types/api';

export function getCompare(presentationId: number) {
  return api<CompareView>(`/api/presentations/${presentationId}/compare`);
}
