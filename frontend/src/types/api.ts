// src/types/api.ts — 백엔드 DTO와 1:1로 맞춘 공통 타입 (필드명·값은 백엔드 문서 그대로)
export type BadgeLevel = 'GOOD' | 'WARN' | 'BAD';
export type AttemptStatus = 'UPLOADING' | 'ANALYZING' | 'DONE' | 'FAILED';

export interface Badge {
  level: BadgeLevel;
  text: string;
}

// 실패 응답 — 모든 에러가 같은 모양 (백엔드 문서 4절)
export interface ApiErrorBody {
  code: string;
  message: string;
}

// 회차 비교 응답 — 명세(노션 3절) 확인 전 임시. 지금은 탭 이동에 쓰는 칸만 적어 둠
export interface CompareAttempt {
  attemptId: number;
  attemptNo: number;
}

export interface CompareView {
  attempts: CompareAttempt[];
}
