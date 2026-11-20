// src/api/videos.ts — 영상 업로드(주소 받기 → S3에 직접 PUT → 완료)와 다시 보기 주소
import { ApiError, api } from '@/api/client';
import { mockCompleteVideoUpload, mockRequestVideoUpload } from '@/mocks/videos';
import type { VideoCompleteResponse, VideoUploadRequest, VideoUploadResponse } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

export const MAX_VIDEO_BYTES = 1024 * 1024 * 1024; // 1GiB — 서버 한도와 같음. 올리기 전에 먼저 막기

// 2-1단계: 업로드 주소 받기
export function requestVideoUpload(request: VideoUploadRequest): Promise<VideoUploadResponse> {
  if (USE_MOCK) return mockRequestVideoUpload(request);
  return api<VideoUploadResponse>('/api/videos/uploads', {
    method: 'POST',
    body: JSON.stringify(request),
  });
}

// 2-2단계: S3에 직접 올리기 — 우리 서버가 아니라 S3로 가서 api()를 쓰지 않음
// 영상 File을 본문에 그대로 넣음 (FormData로 감싸지 않음). 헤더는 받은 것 그대로
export async function putVideoToS3(upload: VideoUploadResponse, video: Blob): Promise<void> {
  if (USE_MOCK) return;
  const res = await fetch(upload.uploadUrl, {
    method: 'PUT',
    headers: upload.headers,
    body: video,
  });
  if (!res.ok)
    throw new ApiError(
      res.status,
      'S3_UPLOAD_FAILED',
      '영상을 올리지 못했어요. 다시 시도해 주세요',
    );
}

// 2-3단계: 업로드 완료 — 서버가 S3에 실제로 올라갔는지·크기가 맞는지 확인
export function completeVideoUpload(videoId: number): Promise<VideoCompleteResponse> {
  if (USE_MOCK) return mockCompleteVideoUpload(videoId);
  return api<VideoCompleteResponse>(`/api/videos/${videoId}/complete`, { method: 'POST' });
}

// 다시 보기 주소 — <video src>에 그대로 넣으면 서버가 S3 임시 주소로 넘겨 줌(302)
export function videoDownloadUrl(videoId: number): string {
  return `${BASE_URL}/api/videos/${videoId}/download`;
}
