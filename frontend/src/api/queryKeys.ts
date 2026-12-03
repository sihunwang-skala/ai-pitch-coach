// src/api/queryKeys.ts — 모든 queryKey는 여기서만 생성
export const queryKeys = {
  proposals: () => ['proposals'] as const,
  proposal: (proposalId: number) => ['proposal', proposalId] as const,
  proposalHome: (proposalId: number) => ['proposalHome', proposalId] as const,
  documents: (proposalId: number) => ['documents', proposalId] as const,
  attempts: (proposalId: number) => ['attempts', proposalId] as const,
  report: (proposalId: number, attemptId: number) => ['report', proposalId, attemptId] as const,
  attemptStatus: (proposalId: number, attemptId: number) =>
    ['attemptStatus', proposalId, attemptId] as const,
  importCandidates: (proposalId: number) => ['importCandidates', proposalId] as const,
  compare: (proposalId: number | null) => ['compare', proposalId] as const,
  myQuestions: (proposalId: number) => ['myQuestions', proposalId] as const,
  keyMessages: (proposalId: number) => ['keyMessages', proposalId] as const,
  script: (proposalId: number) => ['script', proposalId] as const,
  // 문장별 사전 코칭 — 제안 단위로 한꺼번에 무효화할 수 있게 앞 두 칸은 제안까지
  coachingPlans: (proposalId: number) => ['coachingPlan', proposalId] as const,
  coachingPlan: (proposalId: number, messageId: string) =>
    ['coachingPlan', proposalId, messageId] as const,
  qaReport: (proposalId: number) => ['qaReport', proposalId] as const,
  qaPracticeReport: (proposalId: number, talkId: string, practice: number) =>
    ['qaPracticeReport', proposalId, talkId, practice] as const,
  // 저장해 둔 연습 목록 — 마지막 연습의 상태·끝난 시각을 넣어서 새 연습이 끝나면 다시 받음
  qaReportHistory: (proposalId: number, latestKey: string | null) =>
    ['qaReportHistory', proposalId, latestKey] as const,
  qaSavedReport: (proposalId: number, reportId: number) =>
    ['qaSavedReport', proposalId, reportId] as const,
  coachOpener: (proposalId: number, attemptId: number | null) =>
    ['coachOpener', proposalId, attemptId] as const,
  rubric: (version: string) => ['rubric', version] as const,
  // 이 문장 다시 말하기 — 회차·메시지별 연습 목록
  practices: (proposalId: number, attemptId: number, messageId: string) =>
    ['practices', proposalId, attemptId, messageId] as const,
  // 서버가 한도 응답(409)으로 확정한 그 문장의 잠금 이유 — 창을 닫았다 열어도 남게 (화면에서만 씀, 서버 조회 없음)
  practiceLimit: (proposalId: number, attemptId: number, messageId: string) =>
    ['practiceLimit', proposalId, attemptId, messageId] as const,
};
