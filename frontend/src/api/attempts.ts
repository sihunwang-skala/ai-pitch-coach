// src/api/attempts.ts — 회차 만들기·분석 시작·상태 확인·리포트·엔진 결과 가져오기 API 함수
import { api } from '@/api/client';
import {
  mockCancelAttempt,
  mockCreateAttempt,
  mockGetAttempts,
  mockGetAttemptStatus,
  mockGetImportCandidates,
  mockGetReport,
  mockImportFromEngine,
  mockStartAnalysis,
  mockSaveRecording,
} from '@/mocks/attempts';
import type {
  AttemptCreateRequest,
  AttemptImportResponse,
  AttemptStatusResponse,
  AttemptSummary,
  ImportCandidate,
  ReportView,
  VideoSource,
} from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// 1단계: 회차 만들기 — 영상을 올리기 전에 먼저 회차 번호를 받음 (응답 status는 UPLOADING)
export function createAttempt(
  proposalId: number,
  videoSource: VideoSource,
  storeOnly = false,
): Promise<AttemptStatusResponse> {
  if (USE_MOCK) return mockCreateAttempt(videoSource, proposalId);
  const body: AttemptCreateRequest = { videoSource };
  return api<AttemptStatusResponse>(
    `/api/proposals/${proposalId}/attempts${storeOnly ? '?storeOnly=true' : ''}`,
    {
      method: 'POST',
      body: JSON.stringify(body),
    },
  );
}

// 회차 목록 — 회차 번호순 (리포트의 회차 선택, 홈의 회차별 그래프)
export function getAttempts(proposalId: number): Promise<AttemptSummary[]> {
  if (USE_MOCK) return mockGetAttempts(proposalId);
  return api<AttemptSummary[]>(`/api/proposals/${proposalId}/attempts`);
}

// 4단계: 분석 시작 — 업로드 완료한 영상 id + 브라우저 감지 결과(timeline JSON)를 보냄
// timeline이 없으면 시선·몸 지표가 빠져서 꼭 보내야 함. 실시간 촬영의 live_id는 timeline 안(live_caption.live_id)에 넣음
export function startAnalysis(
  proposalId: number,
  attemptId: number,
  videoId: number,
  timeline: Blob | null,
): Promise<AttemptStatusResponse> {
  if (USE_MOCK) return mockStartAnalysis(attemptId);
  const form = new FormData();
  form.append('videoId', String(videoId));
  if (timeline !== null) form.append('timeline', timeline, 'timeline.json');
  return api<AttemptStatusResponse>(`/api/proposals/${proposalId}/attempts/${attemptId}/analyze`, {
    method: 'POST',
    headers: { 'X-External-AI-Consent': 'true' },
    body: form,
  });
}

export function saveRecording(
  proposalId: number,
  attemptId: number,
  videoId: number,
  timeline: Blob,
) {
  if (USE_MOCK) return mockSaveRecording(attemptId, videoId);
  const form = new FormData();
  form.append('videoId', String(videoId));
  form.append('timeline', timeline, 'timeline.json');
  return api<AttemptStatusResponse>(
    `/api/proposals/${proposalId}/attempts/${attemptId}/recording`,
    {
      method: 'POST',
      body: form,
    },
  );
}

// 5단계: 상태 확인 — 분석 중 화면이 5초마다 부름. DONE이면 리포트로, FAILED면 failReason을 보여 줌
export function getAttemptStatus(
  proposalId: number,
  attemptId: number,
): Promise<AttemptStatusResponse> {
  if (USE_MOCK) return mockGetAttemptStatus(attemptId);
  return api<AttemptStatusResponse>(`/api/proposals/${proposalId}/attempts/${attemptId}`);
}

// 회차 취소 — 영상 올리기를 중간에 그만뒀을 때. UPLOADING·FAILED만 (그 외 409). 응답 본문 없음(204)
// 마지막 회차를 지우면 그 회차 번호를 다음 회차가 다시 씀
export function cancelAttempt(proposalId: number, attemptId: number): Promise<void> {
  if (USE_MOCK) return mockCancelAttempt(attemptId);
  return api<void>(`/api/proposals/${proposalId}/attempts/${attemptId}`, { method: 'DELETE' });
}

// 발표 리포트 — DONE인 회차만 (아니면 409)
export function getReport(proposalId: number, attemptId: number): Promise<ReportView> {
  if (USE_MOCK) return mockGetReport(attemptId);
  return api<ReportView>(`/api/proposals/${proposalId}/attempts/${attemptId}/report`);
}

// 엔진 결과 불러오기 목록 (엔진 화면에서 분석한 것 가져오기)
export function getImportCandidates(proposalId: number): Promise<ImportCandidate[]> {
  if (USE_MOCK) return mockGetImportCandidates();
  return api<ImportCandidate[]>(`/api/proposals/${proposalId}/attempts/import-candidates`);
}

// 엔진 리포트 하나를 새 회차로 가져오기
export function importFromEngine(
  proposalId: number,
  engineReportId: string,
): Promise<AttemptImportResponse> {
  if (USE_MOCK) return mockImportFromEngine();
  return api<AttemptImportResponse>(`/api/proposals/${proposalId}/attempts/import`, {
    method: 'POST',
    body: JSON.stringify({ engineReportId }),
  });
}
