// src/api/queryKeys.ts — 모든 queryKey는 여기서만 생성
export const queryKeys = {
  proposals: () => ['proposals'] as const,
  documents: (proposalId: number) => ['documents', proposalId] as const,
  report: (attemptId: number) => ['report', attemptId] as const,
  compare: (proposalId: number | null) => ['compare', proposalId] as const,
  rubric: (version: string) => ['rubric', version] as const,
};
