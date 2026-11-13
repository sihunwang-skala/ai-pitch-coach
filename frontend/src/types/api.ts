// src/types/api.ts — 백엔드 DTO와 1:1로 맞춘 공통 타입 (필드명·값은 백엔드 문서 그대로)
export type BadgeLevel = 'GOOD' | 'WARN' | 'BAD';
export type AttemptStatus = 'UPLOADING' | 'ANALYZING' | 'DONE' | 'FAILED';
export type ProposalStatus = 'IN_PROGRESS' | 'COMPLETED';
export type ProposalStep = 1 | 2 | 3 | 4 | 5 | 6;
export type DocumentType = 'RFP' | 'PROPOSAL_DOC' | 'SLIDES';
export type ExtractStatus = 'PENDING' | 'DONE' | 'FAILED';

export interface Badge {
  level: BadgeLevel;
  text: string;
}

// 실패 응답 — 모든 에러가 같은 모양 (백엔드 문서 4절)
export interface ApiErrorBody {
  code: string;
  message: string;
}

// 회차 비교 화면 (GET /api/proposals/{proposalId}/compare) — 백엔드 compare/를 만들 때 확정
export interface CompareAttempt {
  attemptId: number;
  attemptNo: number; // 1부터 시작
  date: string; // 날짜+시간, 예 '2026-11-09T11:45:00'
  score: number; // 발표 점수 (5점 만점, 예 3.9), 점수 추이 막대에 사용
}

// 회차별 지표 표의 한 줄
export interface CompareMetric {
  key: string; // 예 'SPEED'
  label: string; // 예 '말 속도'
  values: string[]; // 회차 순서대로, 단위까지 붙인 글자 (예 '55%'). attempts와 길이가 같음
  deltaText: string | null; // 첫 회차 대비 변화 (예 '+13%p'). 회차가 1개면 null
  deltaLevel: BadgeLevel | null; // 변화가 좋은지 나쁜지. 판단하지 않으면 null
}

export interface CompareView {
  attempts: CompareAttempt[]; // 회차 번호 오름차순. 회차가 없으면 빈 배열
  metrics: CompareMetric[];
  coachingPoints: string[]; // 다음 회차 코칭 포인트. 없으면 빈 배열
}

// 내 제안 목록 — 카드 하나 (GET /api/proposals)
export interface ProposalSummary {
  id: number;
  title: string;
  clientName: string | null;
  presentationDate: string | null; // 날짜만, 예 '2026-11-28'
  currentStep: ProposalStep; // 1~6
  status: ProposalStatus;
  latestScore: number | null; // 회차가 없으면 null
  supplementCount: number | null; // 제안서 점검(4단계) 전까지 null
  lastWorkedAt: string; // 날짜+시간, 예 '2026-11-05T14:20:00'
}

// 올린 문서 한 건 (GET /api/proposals/{proposalId}/documents)
export interface DocumentResponse {
  id: number;
  type: DocumentType;
  fileName: string;
  version: number; // 같은 종류를 다시 올릴 때마다 1씩 증가
  pageCount: number | null; // 쪽 장 수, 추출 전이면 null
  extractStatus: ExtractStatus;
}
