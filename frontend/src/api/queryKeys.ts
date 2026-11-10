// src/api/queryKeys.ts — 모든 queryKey는 여기서만 생성
export const queryKeys = {
  proposals: () => ['proposals'] as const,
  documents: (presentationId: number) => ['documents', presentationId] as const,
  report: (attemptId: number) => ['report', attemptId] as const,
  compare: (presentationId: number | null) => ['compare', presentationId] as const,
  rubric: (version: string) => ['rubric', version] as const,
};
