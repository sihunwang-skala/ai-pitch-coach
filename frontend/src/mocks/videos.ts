// src/mocks/videos.ts — 영상 업로드 주소 받기·완료 응답 예시 (백엔드 API가 생기기 전까지 사용)
// mock에서는 S3에 실제로 올리지 않음 (api/videos.ts의 putVideoToS3가 mock일 때 건너뜀)
import type { VideoCompleteResponse, VideoUploadRequest, VideoUploadResponse } from '@/types/api';

const UPLOAD_URL_MINUTES = 15;
const sizesByVideoId = new Map<number, number>();
let nextVideoId = 500;

function delay<T>(value: T, ms = 300): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), ms));
}

export function mockRequestVideoUpload(request: VideoUploadRequest): Promise<VideoUploadResponse> {
  const videoId = nextVideoId++;
  sizesByVideoId.set(videoId, request.sizeBytes);
  const expiresAt = new Date(Date.now() + UPLOAD_URL_MINUTES * 60_000).toISOString().slice(0, 19);
  return delay({
    videoId,
    uploadUrl: `mock://s3/videos/${request.attemptId}/${videoId}/original`,
    headers: { 'Content-Type': request.contentType },
    expiresAt,
  });
}

export function mockCompleteVideoUpload(videoId: number): Promise<VideoCompleteResponse> {
  return delay({ videoId, status: 'UPLOADED', sizeBytes: sizesByVideoId.get(videoId) ?? 0 });
}
