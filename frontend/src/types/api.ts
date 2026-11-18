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

// ───────────── 회차 · 영상 · 분석 (승민) ─────────────
// 흐름: 회차 만들기 → 업로드 주소 받기 → S3에 직접 PUT → 업로드 완료 → 분석 시작 → 상태 확인(5초마다) → 리포트

export type VideoSource = 'UPLOAD' | 'RECORDING'; // 파일 업로드 / 앱에서 바로 녹화
export type VideoStatus = 'PENDING' | 'UPLOADED'; // 업로드 주소만 받음 / S3에 올라간 것 확인됨

// 회차 만들기 요청 (POST /api/proposals/{proposalId}/attempts)
export interface AttemptCreateRequest {
  videoSource: VideoSource;
}

// 회차 상태 — 회차 만들기·분석 시작·상태 확인이 모두 이 모양으로 응답
// (POST …/attempts → 201, POST …/attempts/{attemptId}/analyze → 200, GET …/attempts/{attemptId} → 200)
export interface AttemptStatusResponse {
  attemptId: number;
  attemptNo: number; // 제안 안에서의 회차 번호, 1부터
  status: AttemptStatus; // UPLOADING → ANALYZING → DONE / FAILED
  failReason: string | null; // FAILED일 때만. 예 'MediaUrlExpired', 'UPLOAD_INCOMPLETE'
}

// 업로드 주소 받기 (POST /api/videos/uploads)
export interface VideoUploadRequest {
  attemptId: number;
  fileName: string;
  contentType: string; // 예 'video/mp4', 'video/webm'
  sizeBytes: number; // 최대 1GiB
}

export interface VideoUploadResponse {
  videoId: number;
  uploadUrl: string; // S3 presigned PUT 주소 (15분 유효). 이 주소로 영상 File을 본문에 그대로 PUT (FormData 아님)
  headers: Record<string, string>; // PUT 요청에 그대로 넣을 헤더
  expiresAt: string; // 업로드 주소 만료 시각, 예 '2026-11-17T22:15:00'
}

// 업로드 완료 (POST /api/videos/{videoId}/complete) — 서버가 S3에 실제로 있는지, 크기가 맞는지 확인한 결과
export interface VideoCompleteResponse {
  videoId: number;
  status: VideoStatus;
  sizeBytes: number; // S3에 실제로 올라간 크기
}

// 엔진 결과 불러오기 목록의 한 줄 (GET /api/proposals/{proposalId}/attempts/import-candidates) — 엔진 화면에서 분석한 것 가져오기
export interface ImportCandidate {
  engineReportId: string;
  title: string | null;
  rehearsedAt: string | null; // 연습한 시각 (한국 시간)
  durationSec: number | null;
  totalScore: number | null; // 5점 만점
}

// 엔진 리포트 가져오기 응답 (POST /api/proposals/{proposalId}/attempts/import → 201)
export interface AttemptImportResponse {
  attemptId: number;
}

// ───────────── 발표 리포트 (GET /api/proposals/{proposalId}/attempts/{attemptId}/report) ─────────────
// 측정 못 한 값은 0이 아니라 null, 없는 목록은 빈 배열

export interface ReportHeader {
  attemptId: number;
  attemptNo: number;
  proposalTitle: string;
  rehearsedAt: string | null; // 실제로 연습한 시각 (한국 시간)
  durationSec: number | null; // 영상 길이(초)
  totalScore: number | null; // 종합 점수, 5점 만점
  rubricVersion: string | null; // 평가 기준표 버전 (같은 버전끼리만 비교)
}

export type ReportCardKey = 'speechRate' | 'gaze' | 'midPause' | 'filler' | 'missing';

// 지표 카드 — 항상 5개, 순서 고정 (말 속도 · 시선 유지율 · 문장 중간 긴 멈춤 · 군말 · 내용 누락)
export interface ReportCard {
  key: ReportCardKey;
  label: string;
  valueText: string | null; // 화면에는 이 글자를 씀 (예 '313음절/분', '68%')
  value: number | null; // 숫자 값 (시선은 0~1 비율). 측정 못 했으면 null
  delta: number | null; // 직전 회차와의 차이 — 2차에서 채움, 지금은 항상 null
  deltaText: string | null;
}

// 항목에서 가장 고칠 지표
export interface ReportFocus {
  metric: string | null; // 예 'spm'
  label: string | null;
  valueText: string | null;
  target: string | null; // 기준, 예 '270~350'
  score: number | null;
}

// 항목 점수 (발화 속도 · 전달력 · 시선·안정감 · 톤앤매너 · 구성·메시지)
export interface ReportItem {
  key: string; // 엔진 항목 이름, 예 'speech_rate'
  label: string | null;
  score: number | null; // 5점 만점
  inTotal: boolean; // false면 "시험 중: 총점 제외"
  evidence: string[]; // 점수 근거 문장
  improveCount: number; // 이 항목의 고칠 구간 수
  focus: ReportFocus | null;
}

export type ReportAlertType = 'improve' | 'good' | 'hold'; // 고칠 점 / 잘한 점 / 판단 보류(회색)

// 구간별 피드백 — 시작 시각 순
export interface ReportAlert {
  code: string | null; // 예 'FAST_SPEECH', 'BODY_SWAY'. 모르는 코드나 null이면 기본 아이콘
  type: ReportAlertType | null;
  item: string | null; // ReportItem.key와 같은 값
  slide: number | null;
  startSec: number | null;
  endSec: number | null;
  text: string | null;
  tip: string | null;
}

export interface ReportView {
  header: ReportHeader;
  cards: ReportCard[];
  items: ReportItem[];
  alerts: ReportAlert[];
}
