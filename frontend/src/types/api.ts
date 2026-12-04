// src/types/api.ts — 백엔드 DTO와 1:1로 맞춘 공통 타입 (필드명·값은 백엔드 문서 그대로)
export type BadgeLevel = 'GOOD' | 'WARN' | 'BAD';
export type AttemptStatus = 'UPLOADING' | 'ANALYZING' | 'DONE' | 'FAILED';
export type ProposalStatus = 'IN_PROGRESS' | 'COMPLETED';
// 준비 단계 (피그마 v4): 1 자료 올리기 · 2 발표 스크립트(선택) · 3 발표 리허설 · 4 질의응답 연습
export type ProposalStep = 1 | 2 | 3 | 4;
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
  score: number | null; // 발표 점수 100점 (예 73, 발표 리포트의 total100과 같은 값), 점수 추이 막대에 사용. 측정 못 했으면 null
}

// 회차별 지표 표의 한 줄
export interface CompareMetric {
  key: string; // 예 'SPEED'
  label: string; // 예 '말 속도'
  values: string[]; // 회차 순서대로, 단위까지 붙인 글자 (예 '55%'). attempts와 길이가 같음
  deltaText: string | null; // 첫 회차 대비 변화 (예 '+13%p'). 회차가 1개면 null
  deltaLevel: BadgeLevel | null; // 변화가 좋은지 나쁜지. 판단하지 않으면 null
}

// ── 회차 비교 v4 (피그마 '리포트 · 회차 비교') — 백엔드가 아직 주지 않는 칸 (합의용 초안) ──
// 회차마다 숫자만 오고, 고른 두 회차의 차이·목표 판정은 화면이 계산함 (pages/Compare/compareRules.ts)
// 어느 두 회차를 비교할지 화면에서 고르기 때문 (첫 회차와 / 직전 회차와 / 직접 고르기)

// 항목 점수 한 줄 (전달력 · 시선·안정감 · 구성)
export interface CompareItemScore {
  key: string; // 엔진 항목 이름, 예 'delivery'
  label: string;
  score100: number | null; // 100점. 측정 못 했으면 null
}

// 그 회차에 묶인 질의응답 연습의 숫자 (비율은 화면이 계산)
export interface CompareQa {
  questionCount: number; // 물은 질문 수 (처음 질문 + 꼬리질문 + 끼어들기, 답이 없던 질문도 셈 — 백엔드 CompareView와 같음)
  followupReceived: number; // 받은 꼬리질문 수
  followupHandled: number; // 받아낸 꼬리질문 수 (판정이 '맞음'인 꼬리질문)
  unanswered: number; // 답 못한 답변 수 (답 못함 · 답변 없음 · 받아쓰기 실패. 시간이 없어 묻지 못한 질문은 뺌)
}

export interface CompareRound {
  attemptId: number;
  attemptNo: number; // 1부터 시작
  date: string; // 연습한 시각, 예 '2026-11-12T14:07:00'
  total100: number | null; // 발표 점수 100점 (발표 리포트의 ReportScore.total100과 같은 값)
  rubricVersion: string | null; // 점수를 비교할 수 있는 채점 조건
  totalItems: string[]; // 총점에 들어간 항목 id. 모르면 빈 목록
  items: CompareItemScore[]; // 회차마다 같은 순서
  durationSec: number | null; // 발표 시간(초)
  fillerCount: number | null; // 군말 횟수
  fillerInRange: boolean | null; // 군말이 기준 안인지. 모르면 null
  fillerWords: { word: string; count: number }[]; // 자주 나온 군말, 많이 나온 것부터
  gazeRatio: number | null; // 화면(청중)을 본 비율 0~1
  keywords: { text: string; delivered: boolean }[] | null; // 핵심 키워드마다 전달했는지. 키워드 없이 분석했으면 null
  qa: CompareQa | null; // 그 회차에 묶인 질의응답 연습이 없으면 null
}

// 목표 값 — 화면에 숫자를 박아 두지 않게 서버가 줌
export interface CompareTargets {
  presentationMinutes: number | null; // 제한 시간(분). 안 정했으면 null
  gazeRatio: number; // 시선 유지 목표 (예 0.6 = 60% 이상)
  followupHandledRatio: number; // 꼬리질문 받아낸 비율 목표 (예 0.7 이상)
  unansweredRatio: number; // 답 못한 비율 목표 (예 0.1 이하)
}

export interface CompareView {
  attempts: CompareAttempt[]; // 회차 번호 오름차순. 회차가 없으면 빈 배열
  metrics: CompareMetric[];
  coachingPoints: string[]; // 다음 회차 코칭 포인트. 없으면 빈 배열
  // 아래 둘은 백엔드가 주기 시작하면 '?'를 뺌. 없으면 화면은 예전 모양(표 · 막대)을 보여 줌
  rounds?: CompareRound[]; // 회차 번호 오름차순, attempts와 같은 회차
  targets?: CompareTargets;
}

// 내 제안 목록 — 카드 하나 (GET /api/proposals)
export interface ProposalSummary {
  id: number;
  title: string;
  clientName: string | null;
  presentationDate: string | null; // 날짜만, 예 '2026-11-28'
  // 지금 단계 — 서버가 제안 홈과 같은 규칙으로 계산 (자료 없으면 1, 리허설 전이면 3, 리허설을 했으면 4. 스크립트는 선택이라 2가 되지 않음)
  currentStep: ProposalStep;
  scriptImported: boolean; // 발표 대본을 올렸는지 — 카드의 ② 발표 스크립트에 ✓ (제안 홈 scriptImported와 같음)
  qaPracticed: boolean; // 질의응답 연습 리포트가 있는지 — 카드의 ④ 질의응답 연습에 ✓ (제안 홈 qaPracticed와 같음)
  status: ProposalStatus; // 발표일이 지나면 COMPLETED ('지난 발표'). 발표 당일까지는 IN_PROGRESS
  latestScore: number | null; // 가장 최근 끝난 회차의 발표 점수(100점). 리허설 전이면 null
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

// 문서 업로드 주소 (POST /api/proposals/{proposalId}/documents/uploads) — 영상 올리기와 같은 방식
// 이 주소로 파일을 본문에 그대로 PUT(headers를 하나도 빼지 않고) → uploadKey로 업로드 완료(POST …/documents/complete)
export interface DocumentUploadResponse {
  uploadKey: string;
  uploadUrl: string; // S3 presigned PUT 주소 (로컬은 백엔드의 가짜 저장소 주소)
  headers: Record<string, string>;
  expiresAt: string; // 한국 시간, 예 '2026-12-01T22:15:00'
}

// ───────────── 회차 · 영상 · 분석 (승민) ─────────────
// 흐름: 회차 만들기 → 업로드 주소 받기 → S3에 직접 PUT → 업로드 완료 → 분석 시작 → 상태 확인(5초마다) → 리포트

// 파일 업로드 / 앱에서 바로 녹화 / 엔진 화면에서 분석한 것을 가져옴 (ENGINE은 회차 목록에서만 옴, 회차 만들기에 보내면 400)
export type VideoSource = 'UPLOAD' | 'RECORDING' | 'ENGINE';
export type VideoStatus = 'PENDING' | 'UPLOADED'; // 업로드 주소만 받음 / S3에 올라간 것 확인됨

// 회차 만들기 요청 (POST /api/proposals/{proposalId}/attempts)
export interface AttemptCreateRequest {
  videoSource: VideoSource; // UPLOAD 또는 RECORDING (가져온 회차는 가져오기 API로만 만듦)
}

// 회차 상태 — 회차 만들기·분석 시작·상태 확인이 모두 이 모양으로 응답
// (POST …/attempts → 201, POST …/attempts/{attemptId}/analyze → 200, GET …/attempts/{attemptId} → 200)
// 분석 실패 이유 — 화면 문구는 코드별로, 모르는 값이 오면 기본 문구 (엔진의 원래 실패 코드는 서버 로그에만 남김)
export type AttemptFailReason =
  | 'UPLOAD_INCOMPLETE' // 영상이 끝까지 안 올라갔거나 크기가 다름 → 다시 올리기
  | 'VIDEO_URL_EXPIRED' // 분석 대기가 길어 영상 주소가 만료됐고, 자동으로 다시 요청한 것도 실패 → 다시 올리기 (재분석 API 없음)
  | 'VIDEO_TOO_LONG' // 영상이 길이 상한(MAX_VIDEO_MIN)을 넘음 → 줄여서 다시 올리기
  | 'VIDEO_UNREADABLE' // 엔진이 영상 길이를 재지 못함(깨진 파일 등) → mp4로 다시 올리기
  | 'ANALYSIS_FAILED'; // 그 밖의 엔진 분석 실패 → 다시 올리기

// 분석 단계 (분석 중 모달) — 엔진이 분석 중일 때만 옴. 순서: 대기 → 받아쓰기 → 지표 확인 → 리포트 만들기
// 엔진 값을 그대로 넘겨서 모르는 값이 올 수 있음 → 모르는 값은 null처럼 처리
export type AnalysisStage = 'QUEUED' | 'TRANSCRIBING' | 'MEASURING' | 'REPORTING';

export interface AttemptStatusResponse {
  attemptId: number;
  attemptNo: number; // 제안 안에서의 회차 번호, 1부터
  status: AttemptStatus; // UPLOADING → ANALYZING → DONE / FAILED
  failReason: AttemptFailReason | null; // FAILED일 때만
  stage: AnalysisStage | null; // 상태 확인(GET …/attempts/{attemptId})에서 분석 중일 때만. 그 외 null
}

// 회차 목록의 한 줄 (GET /api/proposals/{proposalId}/attempts → 회차 번호순, 회차가 없으면 [])
// 리포트의 회차 선택, 제안 홈의 회차별 막대·발표 시간 추이에 씀
export interface AttemptSummary {
  savedVideoId?: number | null;
  attemptId: number;
  attemptNo: number;
  status: AttemptStatus;
  failReason: AttemptFailReason | null; // FAILED일 때만
  videoSource: VideoSource; // 감지 없이 올린 파일은 시선 지표가 없을 수 있음
  rehearsedAt: string | null; // 연습한 시각 (한국 시간, 예 '2026-11-19T16:04:35')
  durationSec: number | null; // 분석이 끝나야 채워짐
  totalScore: number | null; // 분석이 끝나야 채워짐
  rubricVersion: string | null; // 점수 비교는 같은 버전끼리만
  totalItems: string[]; // 총점에 들어간 항목 id. 이 목록이 같은 회차끼리만 총점을 이음 (리포트가 없으면 [])
  // 분석에 쓴 영상 (리포트 영상 다시 보기와 같음) — 제안 홈 '최근 연습' 썸네일의 첫 화면. 엔진에서 가져온 회차·분석 전이면 null
  // 예전 백엔드는 칸이 없음(undefined) — null과 같이 '없음'
  videoId?: number | null;
}

// 업로드 주소 받기 (POST /api/videos/uploads)
export interface VideoUploadRequest {
  attemptId: number;
  fileName: string;
  contentType: string; // 예 'video/mp4', 'video/webm'
  sizeBytes: number; // 최대 3GiB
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
  presentationMinutes: number | null; // 제한 시간(분) = 제안에 정한 발표 시간. 안 정했으면 null
  videoId: number | null; // 다시 보기 영상 (videoDownloadUrl). 엔진에서 가져온 회차는 영상이 없어 null
  overSec?: number | null; // (예전 백엔드는 안 줌) 엔진 time.over_sec — 녹화 앞 점검 대화를 뺀 길이가 제한을 넘은 초(안 넘었으면 0 이하). 제한이 없거나 옛 리포트면 null
  scoreHoldMessage?: string | null; // (예전 백엔드는 안 줌) 엔진 score_hold.message — 말소리가 30초보다 짧아 총점을 보류했을 때. 보류가 아니면 null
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
  score100: number | null; // 100점으로 바꾼 항목 점수 ((5점 점수 − 1) ÷ 4 × 100). 측정 못 했으면 null
  focus: ReportFocus | null;
  metrics: ReportRangeMetric[]; // 이 항목에서 잰 지표 전부, 엔진 순서 (시험 중 항목도 포함). 항목 카드의 지표 줄
  unmeasured: string[]; // 이 항목에서 못 잰 지표 이름 (예 ['몸 흔들림']). 다 쟀으면 [] → 카드 '일부만 측정'
  comment: string | null; // AI 코치 한마디. 없으면 null
  tip: string | null; // AI 코치 다음 연습 팁. 없으면 null
  checks?: StructureCheck[] | null; // 확인 항목 (W3 C5). structure 항목만 채우고 나머지·옛 리포트는 null. 예전 서버는 칸이 없음
}

// 유형별 확인 항목 (structure 항목만) — 공통 S1~, 설득형 R1·R2, 청중 참여형 P1·P2. pass가 null이면 판단 보류 (P2 등)
export interface StructureCheck {
  id: string;
  label: string;
  pass: boolean | null;
  quote: string; // 인용. 없으면 ''
  rejected: string; // 인정 안 한 이유. 없으면 ''
  waitAfterSec?: number | null; // P1만: 질문 끝 → 다음 발표자 말까지 초. 바로 이어 말했으면 0, 못 쟀으면 null. P1이 아니면 칸 없음
  delivered: number | null; // S1(메시지 전달)만
  total: number | null;
}

// 잰 지표 하나 — 엔진 지표 점수 5점 = 기준 안, 5점 미만 = 기준 밖
export interface ReportRangeMetric {
  metric: string | null; // 엔진 지표 이름, 예 'gaze_front_ratio'
  item: string | null; // ReportItem.key와 같은 값
  label: string | null; // 예 '정면 시선'
  valueText: string | null; // 예 '68%'
  target: string | null; // 예 '80% 이상이면 만점'
  score: number | null; // 5점 만점
  inRange: boolean; // 기준 안이면 true → 전달 지표 표의 "범위 안 / 범위 밖"
}

// 지표 기준 범위 — 요약 카드 "범위 밖 지표 n개", 전달 지표 표
export interface ReportMetricRange {
  measuredCount: number; // 잰 지표 수 (기준 안 + 밖). 0이면 "측정 불가"
  outside: ReportRangeMetric[]; // 기준 밖 지표, 점수가 낮은 것(기준에서 먼 것)부터 (요약 카드)
  metrics: ReportRangeMetric[]; // 잰 지표 전부, 항목 순서(발화 속도 → 전달력 → 시선·안정감 → 톤앤매너) (전달 지표 표)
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

// 회차별 종합 점수 꺾은선의 점 하나
export interface ReportScorePoint {
  attemptId: number;
  attemptNo: number;
  total100: number | null; // 그 회차 100점
}

// 점수 영역 (피그마 v5 div.score-summary). 100점 = (5점 총점 − 1) ÷ 4 × 100, 반올림 (엔진 total_100과 같은 식)
export interface ReportScore {
  total100: number | null; // 이번 회차 100점. 총점이 없으면 null
  basisUsed: number; // 총점에 들어간 항목 수 → "측정한 3개 항목 평균"
  basisOf: number | null; // 총점에 넣을 수 있는 항목 수 (엔진 형식 1.4부터). 옛 리포트면 null
  // 이번 회차와 같은 기준으로 나란히 둘 수 있는 회차들, 회차 순, 이번 회차 포함
  // (끝난 회차 · 이번 회차 이하 · 기준표 버전 같음 · 총점에 들어간 항목 같음 — 서버가 골라서 줌)
  history: ReportScorePoint[];
}

// ── 근거 카드 셋 (항목별 점수를 펼친 아래: 빠뜨린 메시지 · 숫자 대조 · 내 말버릇) ──
export interface ReportMessageCheck {
  id: string | null; // 예 'M1'
  text: string | null; // 메시지 문장 (자료 올리기에서 적은 것)
  quote: string | null; // 말한 문장 인용. 빠뜨렸으면 null
  startSec: number | null; // 말한 시각. 빠뜨렸거나 위치를 못 찾았으면 null
  reason: string | null; // AI가 판단한 이유
}

export interface ReportMessages {
  total: number;
  missed: ReportMessageCheck[]; // 빠뜨린 메시지
  delivered: ReportMessageCheck[]; // 전달한 메시지, 말한 시각 순
}

export interface ReportNumberMismatch {
  sentence: string | null; // 숫자를 말한 문장
  said: string | null; // 말한 숫자 조각 (예 '6개월')
  kind: string | null; // '틀림'(우리 문서와 다름) / '질문 나올 수 있음'(RFP와 다름) / 보류(형식 1.7: '확인해 보세요' 등, numberKindChip)
  source: string | null; // '제안서' / 'RFP' / '발표 자료·스크립트'
  docFragment: string | null; // 문서 쪽 숫자 (예 '7개월')
  docSentence: string | null; // 문서 쪽 문장
  startSec: number | null;
  screenEvidence?: { slide: number; quote: string } | null; // 영상 속 장표에서 확인한 근거
}

export interface ReportNumbers {
  matched: number; // 문서와 맞은 숫자 수
  mismatches: ReportNumberMismatch[]; // 다른 숫자, 말한 시각 순
}

export interface ReportHabits {
  openers: { word: string | null; count: number; scriptCount: number }[]; // 문장 시작 말, 많이 쓴 것부터
  phrases: { text: string | null; count: number; scriptCount: number; perMin: number | null }[]; // 자주 쓴 말
  repeats: { word: string | null; count: number }[]; // 같은 말 두 번
  endings: {
    nida: number; // '~니다'로 끝난 문장 수
    yo: number; // '~요'
    other: number;
    hedgeCount: number; // '~것 같습니다' 횟수
    hedgeFlag: boolean; // 대본보다 많아 알려 줄 만한지 (엔진 판단)
  } | null;
}

export interface ReportEvidence {
  messages: ReportMessages | null; // 꼭 전달할 메시지를 안 정했으면 null
  numbers: ReportNumbers | null; // 제안서·RFP 없이 분석했으면 null
  habits: ReportHabits | null; // 옛 리포트면 null
}

// ── 장별 시간 · 말 빠르기 막대 (영상 다시 보기 아래) ──
export interface ReportSlideSpan {
  order: number; // 1부터, 목록 안 순서. 같은 장이 두 번 나올 수 있어서 칸 key로 씀
  page: number | null; // 발표 자료 쪽 번호. 영상에서 장을 찾았는데 몇 쪽인지 모르면 null → "?장"
  title: string | null;
  startSec: number | null; // 말하지 않고 넘긴 장이면 null
  endSec: number | null;
  durationSec: number | null; // 이 장에 쓴 시간 → 칸 너비
  improveCount: number; // 고칠 점 수 → 1개 이상이면 장을 주황으로
  spm: number | null; // 이 장의 평균 말 속도
  skipped: boolean; // 대사를 하나도 말하지 않은 장 (추정일 때만)
  speedBars: (number | null)[]; // barSec초마다 평균 말 속도. 말이 없던 칸은 null
}

export interface ReportSlideTimeline {
  durationSec: number | null; // 영상 길이 → 아래 눈금
  fastSpm: number; // 이보다 빠른 막대는 주황
  barSec: number; // 막대 하나가 몇 초인지
  estimated: boolean; // 장 구분을 대본으로 추정했는지
  slides: ReportSlideSpan[]; // 발표한 순서 (대본으로 추정했으면 장 번호 순). 같은 장으로 돌아가면 두 번 나옴
}

// ── 제안 홈 (GET /api/proposals/{id}/home) — 숫자만 오고, 카드 문구·배지는 pages/ProposalHome/homeRules.ts가 정함 ──
export type HomeTodoTarget = 'DOCUMENTS' | 'REHEARSAL' | 'QA';

export interface HomeAttempt {
  attemptId: number;
  attemptNo: number;
  durationSec: number | null; // 발표 시간(초)
  messagesDelivered: number | null; // 꼭 전달할 메시지 중 말한 수. 메시지 없이 분석했으면 null
  messagesTotal: number | null;
  fillerCount: number | null; // 군말 횟수
  fillerInRange: boolean | null; // 군말이 기준 안인지. 모르면 null
}

export interface HomeTodo {
  title: string;
  text: string;
  action: string; // 버튼 글자
  target: HomeTodoTarget;
}

export interface ProposalHomeView {
  presentationMinutes: number | null; // 제한 시간(분)
  slidePageCount: number | null; // 발표 자료 장 수. 안 올렸거나 장 수를 모르면 null (올렸는지는 slidesUploaded)
  slidesUploaded: boolean;
  scriptImported: boolean; // 발표 대본을 올렸는지 — ② 완료. 대본을 지웠으면 false
  analyzing: boolean; // 분석 중인 회차가 있는지
  qaPracticed: boolean; // 질의응답 연습을 한 번이라도 했는지 (저장된 질의응답 리포트가 있음) — ④ 완료
  attempts: HomeAttempt[]; // 분석이 끝난 회차, 회차 순
  todos: HomeTodo[]; // 이어서 할 일, 최대 3개 (서버가 고름)
}

export interface ReportView {
  header: ReportHeader;
  score: ReportScore;
  cards: ReportCard[];
  items: ReportItem[];
  metricRange: ReportMetricRange;
  alerts: ReportAlert[];
  evidence: ReportEvidence;
  slideTimeline: ReportSlideTimeline | null; // 장 구분 없이 분석했으면 null
  context?: string[]; // 그 회차에 쓴 상황 (예 ['request']). 옛 리포트면 [] (W3 C5). 예전 서버는 칸이 없음
  scenes?: ReportScenes | null; // 장면 칸이 없는 옛 리포트면 null (W3 C5). 예전 서버는 칸이 없음
}

// ── 리포트 장면 (W3 C5·C9). 백엔드 attempt/dto/ReportScenes.java와 같은 모양 ──

// C9 사전 코칭에서 고른 행동 (CoachingPlanKind는 아래 '문장별 사전 코칭'에 있음)
export type Plan = { kind: CoachingPlanKind; instruction: string; anchorText: string };

export type Observation = {
  status: 'OBSERVED' | 'NOT_OBSERVED' | 'UNAVAILABLE';
  value: number | boolean | null;
  unit: string | null;
  reason: string | null;
};

// 엔진 scene_cards — 겹치지 않는 장면 최대 3장
export interface SceneCard {
  id: string;
  messageId: string | null;
  t0: number;
  t1: number;
  observation: string;
  nextAction: string;
  basis: unknown; // 카드 종류마다 모양이 다른 JSON
  evidenceLevel: '측정' | '관찰';
  confidenceBadge: string;
}

// 엔진 emphasis — 메시지·숫자 문장 하나의 전달 단서. 단서 수(cuesExpected 등)는 내부 진단용이라 화면에 안 씀
export interface EmphasisRow {
  messageId: string | null; // 숫자만 있고 메시지와 안 맞는 문장은 null
  messageText: string | null;
  t0: number;
  t1: number;
  cues: {
    loud: boolean | null;
    pauseAfter: boolean | null;
    pitch: boolean | null;
    gesture: boolean | null;
  };
  selectedPlan: Plan | null; // 같은 메시지 행이 여럿이면 가장 앞 문장에만
  planObservation: Observation | null;
  cuesExpected: number | null;
  cuesMeasurable: number | null;
  cuesObserved: number | null;
  observed: string;
  loudDbDelta: number | null;
  pauseAfter: number | null;
  pitchDelta: number | null;
  fillersBefore: number;
  rateRatio: number | null;
  pauseBefore: number | null;
  labels: string[]; // 수치 전달 · 요청 · 도입 · 마무리. 옛 리포트는 []
}

// 고른 목표의 결과, 메시지마다 하나 — 메시지 정렬에 실패해도 남음 (시각만 null)
export interface CoachingOutcome {
  messageId: string;
  selectedPlan: Plan;
  planObservation: Observation;
  t0: number | null;
  t1: number | null;
}

export interface CaptureCheck {
  badge: string;
  items: Array<{
    kind: string;
    ok: boolean | null;
    value: unknown;
    message: string;
    informational: boolean; // 참고값이라 배지 판정에 안 씀
  }>;
}

export interface ReportScenes {
  coachingOutcomes: CoachingOutcome[]; // 옛 리포트는 []
  cards: SceneCard[];
  emphasis: EmphasisRow[];
  captureCheck: CaptureCheck | null;
  resolved: Array<{ id: string; messageId: string; resolved: boolean }>; // 지난 회차 장면이 이번에 고쳐졌는지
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
// PATCH /api/proposals/{id}  요청 ProposalUpdateRequest → 응답 본문 없음(204) → 상세를 다시 조회
// 제안 전략 (발표 종류) — 설득형 제안 발표 / 청중 참여형 발표 / 기업 발표(예전 값). 이름은 constants/presentationStrategy.ts
export type PresentationStrategy = 'PERSUASIVE' | 'ENGAGEMENT' | 'CORPORATE';

export interface ProposalCreateRequest {
  title: string; // 필수, 255자까지
  clientName: string | null;
  proposalDueDate: string | null; // 제안서 마감 (선택)
  presentationDate: string | null; // 발표 날짜 — D-day와 내 제안 정렬에 씀
  presentationMinutes: number | null; // 발표 시간(분), 1 이상
  qaMinutes: number | null; // 질의응답 시간(분), 1 이상
  presentationStrategy: PresentationStrategy | null; // 제안 전략. 안 골랐으면 null (예전 제안도 null)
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
// POST /api/proposals/{proposalId}/script/slides/{slideNo}/rewrite  요청 ScriptRewriteRequest → 응답 ScriptRewriteResult (저장은 하지 않음, 서버에 저장된 그 장 글을 고침)
//   실패: 429 SCRIPT_REWRITE_DAILY_LIMIT · 503 SCRIPT_REWRITE_UNAVAILABLE · SCRIPT_REWRITE_UNVERIFIED_NUMBER(자료에 없는 숫자) ·
//         SCRIPT_REWRITE_MISSING_MARKS(동작·끊어 읽기 표시 빠짐) · SCRIPT_REWRITE_CHANGED_MEANING(숫자의 조건·뜻이 바뀜, C7) · 400 SCRIPT_REWRITE_EMPTY · SCRIPT_REWRITE_REJECTED · 413(5000자 넘음 포함) · 504 → 화면은 message를 그대로 보여 줌
export type ScriptRewriteMode = 'REWRITE' | 'SHORTER' | 'TONE'; // 이 장 다시 쓰기 / 더 짧게 / 말투 바꾸기

// 꼭 말해야 하는 키워드 하나
export interface ScriptKeyword {
  id: number;
  text: string; // 예 '무중단 전환'
  slideNos: number[]; // 이 키워드가 들어간 장 번호. 어느 장에도 없으면 빈 배열 (키워드 확인 칸의 '들어 있음' 판정용)
  // 사전 코칭을 띄울 장 (백엔드 #378). 글이 들어간 첫 장, 없으면 엔진이 메시지를 뽑을 때 정한 장(지금 대본에 있을 때만), 둘 다 아니면 null
  // coaching-plan 응답의 slideNo와 같은 값. 엔진 메시지는 대본에 글자 그대로 없을 때가 많아서 slideNos로는 장을 못 정함
  // 예전 백엔드(#378 전)는 이 칸이 없음(undefined) → slideNos로 정함. null은 '띄울 장 없음'
  coachingSlideNo?: number | null;
  // 엔진 메시지 고정 ID('M3' 꼴 — 리포트·부분 연습·사전 코칭과 같은 ID). 백엔드 W-B8에서 더함 (#330 제안)
  // 예전 백엔드는 이 칸이 없음(undefined), 엔진 ID를 아직 못 받은 키워드는 null → 사전 코칭을 보여 주지 않음
  messageId?: string | null;
}

// 장표 한 장의 스크립트
export interface ScriptSlide {
  slideNo: number; // 1부터 시작
  title: string | null; // 장표 제목. 읽지 못했으면 null
  sourceText: string | null; // 장표에서 읽은 글자(초안의 근거). 없으면 null
  // 장표 그림 주소 (1시간쯤 뒤 만료 → 못 불러오면 스크립트를 다시 받음). 아직 안 만들었거나 만들지 못했으면 null → 제목을 보여 줌
  imageUrl: string | null;
  text: string; // 스크립트 본문. 아직 안 썼으면 빈 글자
  aiDraft: boolean; // AI가 쓴 초안 그대로면 true, 사용자가 고쳤으면 false
  estimatedSec: number; // 이 장을 말하는 데 걸리는 예상 시간
  recommendedSec: number | null; // 권장 시간. 발표 시간을 정하지 않았으면 null
  keywordCount: number; // 이 장에 들어간 키워드 수
}

export interface ScriptView {
  slides: ScriptSlide[]; // 장 번호 오름차순. 발표 자료를 올리기 전이면 빈 배열
  // 지금 올려 둔 발표 자료가 어느 파일인지 ("문서 번호-v버전"). 자료가 없으면 null
  // 자료가 바뀐 것을 알아채는 데만 씀 → 장표 그림을 새로 기다림 (queries/script.ts)
  slidesKey: string | null;
  keywords: ScriptKeyword[];
  estimatedTotalSec: number;
  limitSec: number | null; // 발표 제한 시간. 정하지 않았으면 null
  importedFile: ScriptImportedFile | null; // 마지막으로 올린 발표 대본. 안 올렸거나 지웠으면 null
}

// 마지막으로 올린 발표 대본 — 파일은 저장하지 않아서 이름과 올린 때만 (자료 올리기의 '발표 대본' 줄)
export interface ScriptImportedFile {
  fileName: string;
  importedAt: string; // 날짜+시간, 예 '2026-12-04T14:20:00'
}

export interface ScriptSlideUpdateRequest {
  text: string;
}

export interface ScriptRewriteRequest {
  mode: ScriptRewriteMode;
}

// AI로 고친 한 장 (POST …/rewrite 응답). 칸은 ScriptSlide와 같고 두 칸을 더함
// 발표 대본 올리기 (자료 올리기의 '발표 대본 (선택)', 12/3)
// POST /api/proposals/{proposalId}/script/import  multipart file(txt·md·docx·pdf) → 응답 ScriptImportResult
//   대본 파일은 저장하지 않고 글만 장마다 나눠 스크립트에 넣음 (있던 글은 덮음, 대본에 없는 장은 그대로)
//   파일 이름과 올린 때는 남김 → ScriptView.importedFile (다시 올리면 덮어씀, 발표 자료가 바뀌어도 남음)
//   실패: 409 SCRIPT_IMPORT_NO_SLIDES(발표 자료 없음) · 400 SCRIPT_IMPORT_UNSUPPORTED · SCRIPT_IMPORT_EMPTY · DOCUMENT_BROKEN
// DELETE /api/proposals/{proposalId}/script/import  → 204. 대본 기록을 지우고 모든 장의 스크립트 글을 비움 (되돌릴 수 없음)
export interface ScriptImportResult {
  slideCount: number; // 발표 자료 장 수
  filledCount: number; // 대본 글을 넣은 장 수
  splitBy: 'MARKER' | 'ORDER'; // MARKER = 대본의 "[슬라이드 3]"·"3장" 표시로 / ORDER = 표시가 없어 문단을 차례대로
  ignoredSlideNos: number[]; // 대본에는 있는데 발표 자료에 없는 장 번호
  truncatedCount: number; // 5000자를 넘어 잘린 장 수
}

export interface ScriptRewriteResult extends ScriptSlide {
  truncated: boolean; // 고친 글이 5000자를 넘어 뒷부분을 잘랐음 (마지막 문장 끝에서)
  barelyShortened: boolean; // '더 짧게'인데 거의 줄지 않음 (지금 글의 85%보다 김)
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
  unlocked: boolean; // 분석이 끝난 발표 리허설이 1회 이상이면 true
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
  answered: boolean; // 건너뛴 질문도 true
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
  skipped: boolean;
}

// 연습 끝 화면
export interface QaSessionSummary {
  sessionId: number;
  questionCount: number;
  answeredCount: number; // 건너뛴 질문은 빼고 셈
  weakCount: number;
  averageAnswerSec: number | null; // 답한 질문이 없으면 null
}

// ── 질의응답 연습 · 내가 추가한 질문 ── (백엔드 PR 88)
// GET /api/proposals/{proposalId}/qa-questions → MyQuestion[] (추가한 순서)
// PUT /api/proposals/{proposalId}/qa-questions   요청 MyQuestionsUpdateRequest → 응답 MyQuestion[] (바뀐 목록)
// 질문 하나씩 더하고 지우는 주소는 없음. 고칠 때마다 목록 전체를 보내서 통째로 바꿈 (빈 목록이면 모두 지움)
// 글이 비었거나 500자 초과, 20개 초과면 400. 글 앞뒤 공백은 서버가 빼고 저장
export interface MyQuestion {
  id: number; // 저장할 때마다 새로 매겨질 수 있음 — 화면의 key와 '지금 고치는 줄' 표시에만 씀
  text: string;
}

export interface MyQuestionsUpdateRequest {
  expectedIds: number[];
  questions: { text: string }[]; // id는 보내지 않음
}

// ── AI 코치 (POST /api/proposals/{proposalId}/coach) — 질문 하나에 답 하나, 저장 안 함 ──
// attemptId가 있으면 그 회차 리포트 + 올린 자료를 근거로, 없으면(리허설 전) 올린 자료만 근거로 답함 (백엔드 #192 · 엔진 #189)
export interface CoachQuestionRequest {
  question: string; // 1~500자
  attemptId?: number; // 근거로 삼을 회차. 리허설 전이면 넣지 않음
}

// 근거가 어디서 나왔나: 발표 전사문 · 스크립트 · 장표 · RFP · 제안서 · 핵심 메시지
export type CoachRefSource = 'TRANSCRIPT' | 'SCRIPT' | 'SLIDES' | 'RFP' | 'PROPOSAL' | 'MESSAGE';

export interface CoachRef {
  quote: string; // 근거 글 (발표자가 한 말 또는 자료의 글)
  source: CoachRefSource;
  page: number | null; // TRANSCRIPT · SCRIPT · SLIDES는 장 번호, RFP · PROPOSAL은 쪽. 모르면 null
  startSec: number | null; // 그 말을 한 시각(초) — TRANSCRIPT만. 누르면 영상이 그 시각부터 재생
  slide: number | null; // 그때 장 번호. 모르면 null
  slideInAnswer: boolean | null; // 답이 말한 장과 같은가. false면 다른 장에서 한 말
}

// 스크립트에 넣을 추천 문장 — [스크립트에 넣기]로 그 장에 바로 넣음
export interface CoachSuggestion {
  slideNo: number; // 넣을 장 (지금 스크립트에 있는 장만 옴)
  text: string; // 넣을 문장
  after: string | null; // 그 장의 이 문장 바로 뒤에 넣음 (지금 스크립트에 그대로 있는 글). null이면 장 끝
  seconds: number; // 말하는 예상 시간(초) — 스크립트 화면 예상 시간과 같은 식 (공백 뺀 글자 ÷ 5, 올림)
}

export interface CoachAnswer {
  answerable: boolean; // false면 근거로 답할 수 없는 질문 (answer가 그 안내)
  answer: string;
  refs: CoachRef[];
  unverifiedNumbers: string[]; // 근거·질문에 없는 숫자 — AI가 지어냈을 수 있어 '확인 필요'로 보여 줌
  unverifiedQuotes: string[]; // 답에 따옴표로 썼는데 근거에 없는 말
  suggestion: CoachSuggestion | null; // 추천 문장이 없는 답이면 null
}

// 창을 열 때 코치가 먼저 거는 한 줄 (GET /api/proposals/{proposalId}/coach/opener?attemptId=)
// 회차들의 메시지 연속 빠짐으로 코드가 만듦 (LLM 없음 → 하루 한도 안 씀). 할 말이 없으면 204 → null
export interface CoachOpener {
  text: string; // 예 "2회차까지 '…' 메시지를 한 번도 말하지 않았어요"
  messageText: string; // 빠뜨린 메시지 글 — 이 글로 "넣을 문장 추천해 줘" 질문을 만듦
  missedInARow: number; // 몇 회차 연속 빠뜨렸나
}

// ── 핵심 키워드 (꼭 전달할 메시지) — 자료 올리기 화면의 '2. 핵심 키워드 정리' ──
// GET /api/proposals/{proposalId}/key-messages → KeyMessage[]
// PUT /api/proposals/{proposalId}/key-messages   요청 KeyMessagesUpdateRequest → 응답 KeyMessage[] (바뀐 목록)
// 하나씩 더하고 지우는 주소는 없음. 바꿀 때마다 목록 전체를 보내서 통째로 바꿈
// (백엔드 keymessage/KeyMessageController와 같은 모양. 11/25에 정한 { text, slide }에서 출처·근거를 같이 보내는 것으로 바뀜)
export type KeyMessageSource = 'AUTO' | 'USER'; // AUTO: AI가 발표 자료에서 뽑은 것을 고름(추천) / USER: 직접 추가

export interface KeyMessage {
  id: number;
  text: string;
  source: KeyMessageSource;
  why: string | null; // 자동 추출 근거. 직접 적었으면 null
  slide: number | null; // 근거가 있는 장. 모르면 null
}

// 목록 한 줄을 저장할 때 보내는 값 (id만 빼고 같음). 최대 10개, 한 줄 300자
export type KeyMessageItem = Omit<KeyMessage, 'id'>;

export interface KeyMessagesUpdateRequest {
  messages: KeyMessageItem[]; // 보낸 순서가 화면 순서. 빈 목록이면 모두 지움
}

// POST /api/proposals/{proposalId}/key-messages/auto → KeyMessageSuggestion[]
// 엔진 AI가 자료에서 뽑은 후보 (저장 안 됨 — 화면이 목록에 넣고 PUT으로 저장). 오래 걸릴 수 있음 (최대 2분)
export interface KeyMessageSuggestion {
  text: string;
  why: string | null; // 왜 꼭 전달할 메시지인지 (엔진 AI가 쓴 근거)
  slide: number | null; // 근거가 있는 장. 모르면 null
}

// ── 이 문장 다시 말하기 · 부분 연습 (작업 명세 C6·F5, 백엔드 W-B5) ──
// 모두 /api/proposals/{proposalId}/attempts/{attemptId} 아래
// POST /practices                           요청 PracticeCreateRequest → 201 PracticeCreateResponse
//   (프론트) uploadUrl로 녹음 파일을 PUT — 받은 headers 그대로
// POST /practices/{practiceId}/upload-url   → 200 PracticeUploadUrlResponse (서명 만료 때 같은 연습의 PUT 주소를 다시 받음, UPLOADING일 때만)
// POST /practices/{practiceId}/analyze      → 200(이미 DONE) 또는 202(분석 중) PracticeView
// GET  /practices?messageId=M1              → 200 PracticeView[] (tryNo 순)
// GET  /practices/{practiceId}/audio        → 200 PracticeAudioResponse (이번 녹음 다운로드 주소)
// 오류: 404 ATTEMPT_NOT_FOUND · PRACTICE_NOT_FOUND · PRACTICE_MESSAGE_NOT_FOUND / 409 REPORT_NOT_DONE · PRACTICE_LIMIT(DONE 3건) ·
//       PRACTICE_AUDIO_NOT_UPLOADED / 429 ANALYSIS_QUEUE_FULL(다른 부분 연습이 계정 슬롯을 씀) / 400 INVALID_INPUT(대사 1~300자) · PRACTICE_AUDIO_INVALID(10MB·형식·60초) /
//       503(엔진 바쁨, Retry-After: 30 — 같은 연습 ID로 다시 분석)
// 음성만 녹음해 확인함 — 손짓·시선은 보지 않고, 전체 점수·누락 통계는 만들지 않음 (F5)
export type PracticeStatus = 'UPLOADING' | 'ANALYZING' | 'DONE' | 'FAILED';

export interface PracticeCreateRequest {
  messageId: string; // 'M1' 꼴
  line: string; // 읽을 대사 (1~300자)
  contentType: string; // audio/webm · audio/ogg · audio/mp4 · audio/wav
  sizeBytes: number; // 0보다 크고 10MB 이하
}

export interface PracticeCreateResponse {
  practiceId: number;
  tryNo: number; // 같은 회차·메시지의 연속 번호 — 실패 뒤에는 3보다 커질 수 있음
  completedCount: number; // 같은 회차·메시지의 DONE 수
  uploadUrl: string;
  headers: Record<string, string>;
  expiresAt: string;
}

export interface PracticeUploadUrlResponse {
  uploadUrl: string;
  headers: Record<string, string>;
  expiresAt: string;
}

export interface PracticeAudioResponse {
  url: string;
}

// 실제 발언을 비교한 결과. ok=null은 근거 부족·음성 불명확으로 판단 보류
export interface PracticeTextCheck {
  ok: boolean | null;
  missing: string[];
  changed: string[];
}

export interface PracticePause {
  afterText: string; // 이 말 뒤의 쉼
  sec: number;
}

export interface PracticeResult {
  saidText: string; // 이번 녹음 받아 적기
  durationSec: number; // 클립 길이. 클립 시각은 0초 = 클립 시작
  content: PracticeTextCheck; // 서버가 고정한 원문 조건 대비 실제 발언
  lineCheck: PracticeTextCheck; // 사용자가 읽으려 한 대사 대비 실제 발언
  pauseComparison: {
    status: 'COMPARABLE' | 'NO_COMMON_BOUNDARY' | 'UNAVAILABLE';
    originalSec: number | null;
    currentSec: number | null;
    deltaSec: number | null;
  };
  pauses: PracticePause[]; // 문장 경계의 쉼
  rateSps: number | null; // 음절/초 (1초 이상 쉼 뺌)
  gesture: 'NOT_MEASURED';
  original: null | {
    quote: string;
    t0: number;
    t1: number;
    rateSps: number | null;
    pauses: PracticePause[];
  }; // 원래 회차의 같은 메시지 구간. 시각·인용을 못 찾았으면 null
}

export interface PracticeView {
  practiceId: number;
  attemptId: number;
  messageId: string;
  tryNo: number;
  completedCount: number;
  line: string;
  status: PracticeStatus;
  failReason: string | null;
  createdAt: string;
  result: PracticeResult | null;
}

// ── 문장별 사전 코칭 (작업 명세 C9, 백엔드 W-B8) ──
// GET /api/proposals/{proposalId}/messages/{messageId}/coaching-plan → CoachingPlanView
//   서버가 그 메시지·장표·대본 판본을 확인해 추천 행동 후보를 줌. 근거가 없으면 후보는 [], 처음 선택은 null
// PUT 같은 경로  요청 CoachingPlanUpdateRequest → 응답 CoachingPlanView
//   kind=null은 선택 해제. 그 판본이 준 후보 하나만 저장. 자료·대본이 바뀌었으면 409(새로 고르라는 안내 — 화면은 서버 문구 그대로)
// messageId는 리포트의 메시지 ID와 같은 'M1' 꼴. 미선택·건너뛰기는 점수에 영향 없음 (F14)
export type CoachingPlanKind = 'PAUSE' | 'VOLUME' | 'PITCH' | 'SLOWER' | 'GESTURE';

// 추천 행동 후보 하나 — 측정할 수 있는 행동만 (C9 관측 가능한 행동)
export interface CoachingCandidate {
  kind: CoachingPlanKind;
  instruction: string; // 행동 지시 (예 '"95% 이상"과 "미달 항목은" 사이에서 한 박자 쉬기')
  anchorText: string; // 그 행동을 붙일 대사 조각
}

export interface CoachingPlanView {
  revision: string; // 메시지·대본·장표·근거 판본을 함께 나타냄. 저장할 때 그대로 돌려보냄
  slideNo: number | null; // 그 메시지가 있는 장. 연결된 장이 없으면 null (추측하지 않음)
  sourceQuote: string | null; // 그 장의 원문 근거 인용
  scriptQuote: string | null; // 대본에서 그 메시지를 말하는 대사
  candidates: CoachingCandidate[];
  selected: CoachingCandidate | null; // 지금 판본에서 고른 후보. 안 골랐으면 null
}

export interface CoachingPlanUpdateRequest {
  revision: string;
  kind: CoachingPlanKind | null; // null = 선택 해제
}

// ── 로그인·회원가입 (/api/auth) ─────────────────────────────
// 간편 로그인 서비스. 주소에는 소문자(google)로 들어감. 카카오·네이버는 12/2에 뺌
export type SocialProvider = 'google';
// 계정을 만든 방법 (이메일 가입 + 구글 간편 로그인)
export type AuthProvider = 'EMAIL' | 'GOOGLE';

// 로그인한 사용자 — GET /api/auth/me, POST /api/auth/login·signup 응답
export interface AuthUser {
  userId: number;
  name: string;
  email: string;
  provider: AuthProvider;
}

// POST /api/auth/signup
export interface SignupRequest {
  name: string;
  email: string;
  password: string;
  agreedToTerms: boolean;
}

// POST /api/auth/login
export interface LoginRequest {
  email: string;
  password: string;
}

// ── 계정 설정 (QA 피드백 16번) ──
// PATCH /api/auth/me — 이름 바꾸기 (응답은 AuthUser). 빈 이름·50자 넘음은 400 INVALID_INPUT
export interface UpdateMeRequest {
  name: string;
}

// PUT /api/auth/me/password — 비밀번호 바꾸기 (204). 이메일로 가입한 계정만
// 지금 비밀번호가 틀리면 400 PASSWORD_MISMATCH · 구글 계정은 409 PASSWORD_NOT_SET · 새 비밀번호 규칙은 가입과 같음(400 INVALID_INPUT)
export interface ChangePasswordRequest {
  currentPassword: string;
  newPassword: string;
}

// DELETE /api/auth/me — 회원 탈퇴 (204, 쿠키도 지움). 이메일 계정은 password를 보냄(틀리면 400 PASSWORD_MISMATCH)
// 구글 계정은 password 없이. 분석 중인 회차가 있으면 409 ACCOUNT_ANALYZING
export interface WithdrawRequest {
  password?: string;
}

// ── 질의응답 리포트 (GET /api/proposals/{proposalId}/qa/report) — 백엔드 #193 · Q&A 서버 #188 ──
// 마지막으로 분석이 끝난 회차의 발표에서 마지막 연습 하나. 채점 중이면 GRADING → 1~2초 뒤 다시 받음
// READY: report 있음 · GRADING: 채점 중 · FAILED: 마지막 연습 리포트를 만들지 못함 · NONE: 끝난 연습이 아직 없음
export type QaReportStatus = 'READY' | 'GRADING' | 'FAILED' | 'NONE';

// 질의응답 리포트 탭의 연습 고르기 한 줄 (GET /qa/report/history, 최근 것부터)
export interface QaReportHistoryItem {
  reportId: number; // GET /qa/report/saved/{reportId}로 그 연습 리포트를 받음
  practice: number; // Q&A 서버의 연습 번호 (발표가 바뀌면 1부터 다시일 수 있어 화면에는 날짜로 보여 줌)
  practicedAt: string; // 연습이 끝난 시각 (한국 시간), 예 '2026-12-02T16:21:03'
  talkId?: string; // 그 연습의 발표 번호 — 종료 직후 연 리포트(talkId·practice)가 목록의 어느 줄인지 찾을 때
  round?: number; // 이 제안에서 몇 번째 연습인지 (1부터, 끝난 순서). 화면은 'N회차'로 보여 줌
}

export interface QaReportResponse {
  status: QaReportStatus;
  report: QaReport | null; // READY일 때만
}

// 답 판정 — 채점 전이거나 평가에 실패한 답은 null
export type QaVerdict = '맞음' | '부분 맞음' | '틀림' | '모름';

export interface QaReport {
  practice: number; // 몇 번째 연습 (녹화를 새로 해도 이어짐)
  // 아래 ?가 붙은 칸은 Q&A #196 · 백엔드 be-qa-report-fields부터 옴. 그 전 서버나 예전에 저장한 리포트는 없거나 null
  practicedAt?: string | null; // 이 연습이 끝난 시각 (ISO-8601, UTC)
  practiceDates?: Record<string, string> | null; // 연습 번호 → 끝난 시각 (Q&A 서버가 지금 들고 있는 연습만)
  summary: QaReportSummary;
  evaluators: QaEvaluatorCard[]; // 위원별 카드
  sets: QaQuestionSet[]; // 질문과 꼬리질문 묶음 (위원이 처음 물은 질문 하나 + 그 꼬리질문·끼어들기)
  unanswered: QaUnanswered[]; // 답하지 못한 질문
  comingBack: QaComingBack; // 다음 연습에 다시 나오는 질문
}

export interface QaReportSummary {
  verdicts: Partial<Record<QaVerdict, number>>; // 판정별 답 수
  avgSeconds: number | null; // 평균 답변 시간(초)
  answers: number | null; // 답한 수
  first: number | null; // 처음 질문 수
  followups: number | null; // 꼬리질문 수
  interjections: number | null; // 끼어들기 수
  graded: number | null; // 채점한 답 수
}

// 위원별 판정: 잘 받아냄 · 흔들림 · 막힘 · 평가하지 못함
export interface QaEvaluatorCard {
  key: string; // business · tech · security · price · people · external
  name: string; // 예 "기술 평가위원"
  verdict: string;
  looksAt?: string | null; // 위원이 보는 것 (예 "구조, 개발, 데이터, AI …")
  questions: number | null;
  followups: number | null;
  interjections: number | null;
  good: string[];
  improve: string[];
}

// 묶음 상태: 충분 · 보통 · 약함 · 답변 없음 · 평가하지 못함
export interface QaQuestionSet {
  n: number;
  evaluator: string; // 위원 key (evaluators의 key와 같음)
  status: string;
  followups: number | null;
  interjections: number | null;
  talkSeconds?: number | null; // 대화 시간: 질문을 읽기 시작해서 마지막 답변이 끝날 때까지(초)
  items: QaAnswerItem[];
}

export type QaItemKind = 'question' | 'followup' | 'interjection';

export interface QaAnswerItem {
  n: number;
  ref?: string | null; // 묶음 안 번호: 질문 "3", 꼬리질문·끼어들기 "3-1"
  kind: QaItemKind;
  label: string | null; // 예 "질문" · "꼬리질문"
  question: string;
  answer: string | null; // 발표자가 답한 말 (받아쓰기)
  verdict: QaVerdict | null;
  tags: string[]; // 예 "근거 없음"
  seconds: number | null; // 답하는 데 걸린 시간
  good: string | null;
  improve: string | null;
  betterAnswer: string | null; // 자료에서 만든 예시 답. 빈 글이면 못 만듦
  needsCheck: boolean | null;
  evidence: { source: string; quote: string }[]; // 예시 답의 근거 (제안서 · RFP …)
  lens: string | null; // 위원이 본 관점 (예 "성능·안정성")
  mine: boolean | null; // 내가 추가한 질문
  review: boolean | null; // 지난 연습에서 다시 나온 질문
  interruptKind: string | null;
}

// 답 못함(모름) · 답변 없음 · 받아쓰기 실패 · 시간이 없어 묻지 못함
export interface QaUnanswered {
  question: string;
  kind: QaItemKind;
  reason: string;
  ref?: string | null; // items의 ref와 같은 번호. 시간이 없어 묻지 못한 질문은 null
  evaluator?: string | null; // 위원 key
}

// next: 다음 연습에 나옴 · later: 맞혀서 몇 회차 뒤 한 번 더 · done: 두 번 맞혀 끝 (화면은 next만 보여도 됨)
export interface QaComingBack {
  next: QaComingQuestion[];
  later: QaComingQuestion[];
  done: QaComingQuestion[];
}

export interface QaComingQuestion {
  question: string;
  reason: string | null; // 예 "틀렸거나 부족했던 질문" · "내가 추가한 질문"
  fromPractice: number | null; // 몇 번째 연습부터 나오나
  correct: number | null; // 맞힌 횟수
  need: number | null; // 끝나려면 맞혀야 하는 횟수
}

// POST /api/proposals/{proposalId}/qa/report/next-round → QaComingBack
// 리포트의 + 버튼: 다음 연습에 질문 넣기·빼기 (각 20개, 질문 500자까지). '내 질문'(매 연습 묻는 것)과 다름 — 다음 한 번만
export interface QaNextRoundRequest {
  add: string[];
  remove: string[];
}

// ── 녹화 중 실시간 받아쓰기 조각 (POST /api/proposals/{proposalId}/live/{liveId}/chunks) — #15 ──
// 이 조각에서 받아 적은 단어. 시각은 녹화 시작부터 초. 화면은 실시간 지표의 채움말 세기에만 씀
export interface LiveWord {
  word: string;
  start: number;
  end: number;
}

export interface LiveChunkResponse {
  words: LiveWord[];
}
