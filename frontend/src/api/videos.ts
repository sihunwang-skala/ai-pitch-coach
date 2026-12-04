// src/api/videos.ts — 영상 업로드(주소 받기 → S3에 직접 PUT → 완료)와 다시 보기 주소
import { ApiError, api } from '@/api/client';
import { mockCompleteVideoUpload, mockRequestVideoUpload } from '@/mocks/videos';
import type { VideoCompleteResponse, VideoUploadRequest, VideoUploadResponse } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

export const MAX_VIDEO_BYTES = 3 * 1024 * 1024 * 1024; // 3GiB — 서버 한도(VideoService.MAX_SIZE_BYTES)와 같음. 올리기 전에 먼저 막기
// 엔진 받기 한도(MEDIA_MAX_MB 3584)는 이보다 조금 커서, 크기 초과는 늘 화면·백엔드에서 먼저 막힘
// 영상 길이 상한(분) — 엔진 MAX_VIDEO_MIN 기본값과 같음 (엔진 #118). 넘으면 엔진이 분석 전에 실패시켜서, 올리기 전에 먼저 막음
// 엔진 값을 바꾸면 여기도 같이 바꿔야 함 (서버가 알려 주는 API는 없음)
export const MAX_VIDEO_MIN = 20;

// 2-1단계: 업로드 주소 받기
export function requestVideoUpload(request: VideoUploadRequest): Promise<VideoUploadResponse> {
  if (USE_MOCK) return mockRequestVideoUpload(request);
  return api<VideoUploadResponse>('/api/videos/uploads', {
    method: 'POST',
    body: JSON.stringify(request),
  });
}

const MOCK_UPLOAD_STEPS = 5; // 가짜 데이터일 때 올라가는 척하는 횟수 (0.2초 간격)

// 가짜 데이터일 때: 실제로 올리지 않고 진행률만 1초에 걸쳐 0 → 1로 알림
function mockPutVideo(onProgress?: (ratio: number) => void): Promise<void> {
  return new Promise((resolve) => {
    let step = 0;
    const timer = setInterval(() => {
      step += 1;
      onProgress?.(step / MOCK_UPLOAD_STEPS);
      if (step === MOCK_UPLOAD_STEPS) {
        clearInterval(timer);
        resolve();
      }
    }, 200);
  });
}

// 2-2단계: S3에 직접 올리기 — 우리 서버가 아니라 S3로 가서 api()를 쓰지 않음
// 영상 File을 본문에 그대로 넣음 (FormData로 감싸지 않음)
// fetch는 올라간 양을 알려 주지 않아서 XMLHttpRequest를 씀. onProgress에는 올라간 비율(0~1)이 들어옴
// S3 서명 규칙 (승민 님, 11/20): 받은 headers를 하나도 빼지 않고 그대로 넣기, Content-Length는 직접 넣지 않기(브라우저가 넣음)
export function putVideoToS3(
  upload: VideoUploadResponse,
  video: Blob,
  onProgress?: (ratio: number) => void,
): Promise<void> {
  if (USE_MOCK) return mockPutVideo(onProgress);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const fail = () =>
      reject(
        new ApiError(xhr.status, 'S3_UPLOAD_FAILED', '영상을 올리지 못했어요. 다시 시도해 주세요'),
      );
    xhr.open('PUT', upload.uploadUrl);

    // 받은 headers를 하나도 빼지 않고 그대로 넣음 — 하나라도 다르면 S3가 SignatureDoesNotMatch로 거절함
    Object.entries(upload.headers).forEach(([name, value]) => {
      xhr.setRequestHeader(name, value);
    });

    // 올라간 양을 받을 때마다 비율(0~1)로 알림. 전체 크기를 모르면(lengthComputable이 false) 알리지 않음
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total);
    };

    // 다 올라갔을 때: 2xx면 성공, 아니면 실패
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : fail());
    xhr.onerror = fail; // 인터넷이 끊기는 등 요청 자체가 실패
    xhr.onabort = fail;
    // TODO: 올리기 취소 버튼을 만들 때 xhr.abort()를 부를 수 있게 열어 주기 (AbortSignal을 받는 방식)
    xhr.send(video);
  });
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
