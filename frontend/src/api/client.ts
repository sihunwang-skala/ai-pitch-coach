// src/api/client.ts — 모든 요청이 거치는 공통 함수 (실패하면 반드시 ApiError를 throw)
import type { ApiErrorBody } from '@/types/api';

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''; // 비워 두면 Vite proxy(/api)를 탐
export const FALLBACK_MESSAGE = '요청을 처리하지 못했어요'; // 서버가 에러 본문을 못 보냈을 때 (서버 꺼짐 등)

export class ApiError extends Error {
  status: number;
  code: string | null; // 백엔드 ErrorCode 이름. 본문이 없으면 null

  constructor(status: number, code: string | null, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

function isApiErrorBody(body: unknown): body is ApiErrorBody {
  if (typeof body !== 'object' || body === null) return false;
  return (
    'code' in body &&
    typeof body.code === 'string' &&
    'message' in body &&
    typeof body.message === 'string'
  );
}

// 백엔드 에러 형식 { code, message }를 이 한 곳에서만 해석
async function toApiError(res: Response): Promise<ApiError> {
  try {
    const body: unknown = await res.json();
    if (isApiErrorBody(body)) return new ApiError(res.status, body.code, body.message);
  } catch {
    // 본문이 JSON이 아니면 아래 기본 문구 사용
  }
  return new ApiError(res.status, null, FALLBACK_MESSAGE);
}

// 로그인이 필요한 요청이 401을 받았을 때 할 일 (lib/session.ts가 넣어 줌. client가 session을 직접 부르면 서로 물고 물림)
// capture: 요청을 보낼 때의 로그인 상태, handle: 401이 오면 그 상태를 받아 로그인을 지울지 정함
export interface UnauthorizedHandler {
  capture: () => unknown;
  handle: (captured: unknown) => void;
}

let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null) {
  unauthorizedHandler = handler;
}

// /api/auth/*의 401은 '비밀번호가 틀림', '로그인 안 함' 같은 답이라 로그인을 지우지 않음 (부른 쪽에서 처리)
function isAuthPath(path: string): boolean {
  return path.startsWith('/api/auth/');
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  // 파일 업로드(FormData)는 브라우저가 Content-Type과 boundary를 붙여야 해서 헤더를 넣지 않음
  const isFormData = init?.body instanceof FormData;
  const watch401 = !isAuthPath(path);
  const captured = watch401 ? unauthorizedHandler?.capture() : undefined;
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: isFormData ? undefined : { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    const error = await toApiError(res);
    if (res.status === 401 && watch401) unauthorizedHandler?.handle(captured);
    throw error;
  }
  // 204(본문 없음, 예: 삭제)는 읽을 JSON이 없어서 res.json()을 부르면 에러가 남
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
