// src/api/practices.ts — 이 문장 다시 말하기(부분 연습) API 함수 (작업 명세 C6, 백엔드 W-B5)
import { ApiError, api } from '@/api/client';
import {
  mockAnalyzePractice,
  mockCreatePractice,
  mockGetPracticeAudio,
  mockGetPractices,
  mockPutPracticeAudio,
  mockRenewPracticeUploadUrl,
} from '@/mocks/practices';
import type {
  PracticeAudioResponse,
  PracticeCreateRequest,
  PracticeCreateResponse,
  PracticeUploadUrlResponse,
  PracticeView,
} from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

const PUT_FAILED = '녹음을 올리지 못했어요. 다시 시도해 주세요';

function base(proposalId: number, attemptId: number): string {
  return `/api/proposals/${proposalId}/attempts/${attemptId}/practices`;
}

export function createPractice(
  proposalId: number,
  attemptId: number,
  body: PracticeCreateRequest,
): Promise<PracticeCreateResponse> {
  if (USE_MOCK) return mockCreatePractice(attemptId, body);
  return api<PracticeCreateResponse>(base(proposalId, attemptId), {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// 서명이 만료됐을 때 같은 연습의 PUT 주소를 다시 받음 (UPLOADING일 때만)
export function renewPracticeUploadUrl(
  proposalId: number,
  attemptId: number,
  practiceId: number,
): Promise<PracticeUploadUrlResponse> {
  if (USE_MOCK) return mockRenewPracticeUploadUrl(practiceId);
  return api<PracticeUploadUrlResponse>(`${base(proposalId, attemptId)}/${practiceId}/upload-url`, {
    method: 'POST',
  });
}

// 받은 주소로 녹음 파일을 PUT. 받은 headers를 하나도 빼지 않고 넣음 — 다르면 S3가 서명이 안 맞는다고 거절함
// 403(서명 만료 등)은 status를 그대로 담아 던짐 → 부르는 쪽이 주소를 다시 받아 한 번 더 올림
export async function putPracticeAudio(
  upload: PracticeUploadUrlResponse,
  audio: Blob,
  practiceId: number,
): Promise<void> {
  if (USE_MOCK) return mockPutPracticeAudio(practiceId, audio);
  let res: Response;
  try {
    res = await fetch(upload.uploadUrl, { method: 'PUT', headers: upload.headers, body: audio });
  } catch {
    throw new ApiError(0, 'S3_UPLOAD_FAILED', PUT_FAILED);
  }
  if (!res.ok) throw new ApiError(res.status, 'S3_UPLOAD_FAILED', PUT_FAILED);
}

// 분석 접수. 이미 DONE이면 200 결과, 분석 중이면 202 — 둘 다 PracticeView
export function analyzePractice(
  proposalId: number,
  attemptId: number,
  practiceId: number,
): Promise<PracticeView> {
  if (USE_MOCK) return mockAnalyzePractice(practiceId);
  return api<PracticeView>(`${base(proposalId, attemptId)}/${practiceId}/analyze`, {
    method: 'POST',
  });
}

// 그 메시지의 연습 목록 (tryNo 순) — 상태·완료 횟수는 이걸로 갱신
export function getPractices(
  proposalId: number,
  attemptId: number,
  messageId: string,
): Promise<PracticeView[]> {
  if (USE_MOCK) return mockGetPractices(attemptId, messageId);
  return api<PracticeView[]>(
    `${base(proposalId, attemptId)}?messageId=${encodeURIComponent(messageId)}`,
  );
}

// 녹음 다시 듣기 주소
export function getPracticeAudio(
  proposalId: number,
  attemptId: number,
  practiceId: number,
): Promise<PracticeAudioResponse> {
  if (USE_MOCK) return mockGetPracticeAudio(practiceId);
  return api<PracticeAudioResponse>(`${base(proposalId, attemptId)}/${practiceId}/audio`);
}
