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

// ─────────────────────────────────────────────────────────────
// 아래부터는 합의용 초안 (인서 담당 API). 백엔드를 만들면서 바뀌면 이 파일을 먼저 고침
// 시간은 초 단위 숫자(이름 끝에 Sec), 날짜는 'YYYY-MM-DD', 날짜+시간은 'YYYY-MM-DDTHH:mm:ss'
// ─────────────────────────────────────────────────────────────

// ── 로그인 (계정 5개 고정, 회원가입 없음) ──
// 주소는 인프라 답을 기다리는 중: /api/auth/** 는 지금 배포에서 Spring으로 가지 않음
// POST /api/auth/login  요청 LoginRequest → 응답 UserResponse (로그인 상태는 쿠키로 유지)
// GET  /api/auth/me     응답 UserResponse (로그인 안 했으면 401)
// POST /api/auth/logout 응답 본문 없음
export interface LoginRequest {
  email: string;
  password: string;
}

export interface UserResponse {
  id: number;
  email: string;
  name: string;
}

// ── 제안 만들기·고치기 (백엔드 proposal/dto에 이미 있는 모양 그대로) ──
// POST  /api/proposals       요청 ProposalCreateRequest → 응답 ProposalCreateResponse
// GET   /api/proposals/{id}  응답 ProposalDetailResponse
// PATCH /api/proposals/{id}  요청 ProposalUpdateRequest → 응답 ProposalDetailResponse
export interface ProposalCreateRequest {
  title: string; // 필수, 255자까지
  clientName: string | null;
  proposalDueDate: string | null; // 제안서 마감 (선택)
  presentationDate: string | null; // 발표 날짜 — D-day와 내 제안 정렬에 씀
  presentationMinutes: number | null; // 발표 시간(분), 1 이상
  qaMinutes: number | null; // 질의응답 시간(분), 1 이상
}

export interface ProposalCreateResponse {
  id: number;
}

export type ProposalUpdateRequest = ProposalCreateRequest;

export interface ProposalDetailResponse extends ProposalCreateRequest {
  id: number;
  currentStep: ProposalStep;
  status: ProposalStatus;
  engineProjectId: string | null;
  latestAttemptId: number | null; // 회차가 없으면 null
  createdAt: string;
  updatedAt: string;
}

// ── 발표 스크립트 ──
// GET  /api/proposals/{proposalId}/script                           응답 ScriptView
// PUT  /api/proposals/{proposalId}/script/slides/{slideNo}          요청 ScriptSlideUpdateRequest → 응답 ScriptView
// POST /api/proposals/{proposalId}/script/slides/{slideNo}/rewrite  요청 ScriptRewriteRequest → 응답 ScriptSlide (저장은 하지 않음)
export type ScriptRewriteMode = 'REWRITE' | 'SHORTER' | 'TONE'; // 이 장 다시 쓰기 / 더 짧게 / 말투 바꾸기

// 꼭 말해야 하는 키워드 하나
export interface ScriptKeyword {
  id: number;
  text: string; // 예 '무중단 전환'
  slideNos: number[]; // 이 키워드가 들어간 장 번호. 어느 장에도 없으면 빈 배열
}

// 장표 한 장의 스크립트
export interface ScriptSlide {
  slideNo: number; // 1부터 시작
  title: string | null; // 장표 제목. 읽지 못했으면 null
  sourceText: string | null; // 장표에서 읽은 글자(초안의 근거). 없으면 null
  text: string; // 스크립트 본문. 아직 안 썼으면 빈 글자
  isAiDraft: boolean; // AI가 쓴 초안 그대로면 true, 사용자가 고쳤으면 false
  estimatedSec: number; // 이 장을 말하는 데 걸리는 예상 시간
  recommendedSec: number | null; // 권장 시간. 발표 시간을 정하지 않았으면 null
  keywordCount: number; // 이 장에 들어간 키워드 수
}

export interface ScriptView {
  slides: ScriptSlide[]; // 장 번호 오름차순. 발표 자료를 올리기 전이면 빈 배열
  keywords: ScriptKeyword[];
  estimatedTotalSec: number;
  limitSec: number | null; // 발표 제한 시간. 정하지 않았으면 null
}

export interface ScriptSlideUpdateRequest {
  text: string;
}

export interface ScriptRewriteRequest {
  mode: ScriptRewriteMode;
}

// ── 질의응답 연습 ──
// GET    /api/proposals/{proposalId}/qa                              응답 QaOverview
// GET    /api/proposals/{proposalId}/qa/questions                    응답 QaQuestion[]
// POST   /api/proposals/{proposalId}/qa/questions                    요청 QaQuestionRequest → 응답 QaQuestion
// PUT    /api/proposals/{proposalId}/qa/questions/{questionId}       요청 QaQuestionRequest → 응답 QaQuestion
// DELETE /api/proposals/{proposalId}/qa/questions/{questionId}       응답 본문 없음
// POST   /api/proposals/{proposalId}/qa/sessions                     요청 QaSessionCreateRequest → 응답 QaSessionView
// POST   /api/proposals/{proposalId}/qa/sessions/{sessionId}/answers multipart(QaAnswerFields + audio 파일) → 응답 QaSessionView
// POST   /api/proposals/{proposalId}/qa/sessions/{sessionId}/finish  응답 QaSessionSummary
export type QaPanelType = 'SECURITY' | 'TECH' | 'BUSINESS' | 'PRICE'; // 평가위원: 보안 / 기술 / 사업 / 가격
export type QaQuestionSource = 'AI' | 'REPORT' | 'MANUAL'; // AI가 뽑음 / 리포트에서 추가 / 직접 추가
export type QaResult = 'GOOD' | 'WEAK'; // 좋음 / 약함
export type QaSessionMode = 'WEAK' | 'NEW' | 'SELECTED'; // 약한 질문만 다시 / 새 질문으로 / 목록에서 고르기
export type QaSessionStatus = 'IN_PROGRESS' | 'DONE';

// 질의응답 연습 첫 화면 (잠김 여부와 선택지 옆 숫자)
export interface QaOverview {
  isUnlocked: boolean; // 분석이 끝난 발표 리허설이 1회 이상이면 true
  doneAttemptCount: number;
  weakQuestionCount: number;
  savedQuestionCount: number; // 예상 질문 목록에 모아 둔 질문 수
}

// 예상 질문 목록의 한 줄
export interface QaQuestion {
  id: number;
  text: string;
  panel: QaPanelType;
  source: QaQuestionSource;
  latestResult: QaResult | null; // 아직 연습 안 했으면 null
}

export interface QaQuestionRequest {
  text: string;
  panel: QaPanelType;
}

export interface QaSessionCreateRequest {
  mode: QaSessionMode;
  panels: QaPanelType[]; // 어느 평가위원이 물을지. 빈 배열이면 전부
  answerLimitSec: number; // 질문 하나당 답변 시간
  questionIds: number[]; // mode가 SELECTED일 때만 씀. 아니면 빈 배열
}

// 연습 중인 질문 하나. 질문은 목소리로만 들려주므로 글자는 주지 않음 (글자는 질의응답 리포트에서)
export interface QaSessionQuestion {
  questionId: number;
  order: number; // 1부터 시작
  panel: QaPanelType;
  audioUrl: string; // 질문을 읽어 주는 음성 주소 — 만드는 방식(서버 TTS / 브라우저)은 아직 미정
  isAnswered: boolean; // 건너뛴 질문도 true
}

export interface QaSessionView {
  id: number;
  status: QaSessionStatus;
  answerLimitSec: number;
  questions: QaSessionQuestion[]; // order 오름차순
}

// 답변 올리기의 글자 칸 (파일 칸 이름은 audio, 건너뛰면 파일 없음)
export interface QaAnswerFields {
  questionId: number;
  durationSec: number;
  isSkipped: boolean;
}

// 연습 끝 화면
export interface QaSessionSummary {
  sessionId: number;
  questionCount: number;
  answeredCount: number; // 건너뛴 질문은 빼고 셈
  weakCount: number;
  averageAnswerSec: number | null; // 답한 질문이 없으면 null
}
