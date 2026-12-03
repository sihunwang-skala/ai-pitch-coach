// pages/Report/practiceRules.ts — 이 문장 다시 말하기 규칙 (W-F4, 작업 명세 C6·F5)
// 음성만 녹음(최대 60초) → 연습 만들기 → presigned 주소로 PUT → 분석 접수 → 목록 조회로 상태·완료 횟수 갱신
// 같은 회차·메시지에 분석이 끝난(DONE) 연습은 3번까지. 업로드 실패·분석 실패는 완료 횟수에 안 들어감
// 만들기는 안 올린 것·실패한 것까지 10번까지 (#359 — 넘으면 409 PRACTICE_TRY_LIMIT, 이 회차에선 다시 안 풀림)
// 엔진이 바쁘거나(503) 업로드가 실패하면 같은 연습 ID로 다시 시도함
import { ApiError } from '@/api/client';
import { selectedPlanOf } from './coachingRules';
import type { ReportWithScenes } from './sceneTypes';
import type {
  PracticeCreateRequest,
  PracticeCreateResponse,
  PracticeResult,
  PracticeTextCheck,
  PracticeUploadUrlResponse,
  PracticeView,
} from '@/types/api';

export const MAX_PRACTICE_DONE = 3;
export const MAX_PRACTICE_TRIES = 10; // 백엔드 PracticeStore.MAX_TRIES와 같음
export const MAX_RECORD_SEC = 60;
export const MAX_LINE_LENGTH = 300;

// 대본에서 말하지 않는 글자 — 무대 지시("[손 들기]")와 끊어 읽기 표시("/", "//")
// 엔진 analysis/coaching_plan.py의 STAGE·normalized와 같은 규칙 (#379 은주 님 리뷰)
// 숫자 사이 슬래시("1/2", "12/4")는 수치라 남기고, 띄어 쓴 분수("1 / 2")는 "1/2"로 붙임
const STAGE_MARK = /\[[^\]]*\]/g;
const NUMBER_SLASH = /(\d)\s*\/\s*(?=\d)/g;
const BREAK_MARK = /(?<!\d)\/|\/(?!\d)/g;

function spokenLine(text: string): string {
  return text
    .replace(STAGE_MARK, ' ')
    .replace(NUMBER_SLASH, '$1/')
    .replace(BREAK_MARK, ' ')
    .replace(/[ \t]+/g, ' ')
    .trim();
}

// 읽을 대사의 처음 값 (12/4 은주 님)
// 고른 목표가 쉼(PAUSE)이면 그 목표의 대본 두 줄(anchorText) — 메시지 한 문장만 읽으면 문장 경계가 없어서
// 쉼 비교가 늘 '같은 경계 없음'이 됨. 줄바꿈은 두고, 줄마다 말하지 않는 글자를 빼고, 빈 줄은 버림
// 쉼 목표가 없거나, 빼고 나니 비었거나, 300자를 넘으면 메시지 글
export function practiceLine(
  report: ReportWithScenes,
  messageId: string,
  messageText: string | null,
): string {
  const fallback = messageText ?? '';
  const plan = selectedPlanOf(report, messageId);
  if (plan?.kind !== 'PAUSE') return fallback;
  const line = plan.anchorText
    .split(/\r?\n/)
    .map(spokenLine)
    .filter((row) => row !== '')
    .join('\n');
  if (line === '' || line.length > MAX_LINE_LENGTH) return fallback;
  return line;
}

// 서버가 받는 녹음 형식 (MIME의 세미콜론 앞부분)
const ALLOWED_TYPES = ['audio/webm', 'audio/ogg', 'audio/mp4', 'audio/wav'];

// MediaRecorder에 줄 형식 — 브라우저가 지원하는 것 중 앞에서부터. 하나도 없으면 null(브라우저 기본)
const RECORDER_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/mp4',
];

export function pickRecorderMime(isSupported: (type: string) => boolean): string | null {
  return RECORDER_TYPES.find((type) => isSupported(type)) ?? null;
}

// 서버에 보낼 형식 — 세미콜론 앞만. 받지 않는 형식이면 null
export function audioContentType(mime: string): string | null {
  const base = mime.split(';')[0].trim().toLowerCase();
  return ALLOWED_TYPES.includes(base) ? base : null;
}

export function shouldAutoStop(elapsedSec: number): boolean {
  return elapsedSec >= MAX_RECORD_SEC;
}

// ── 보내기 흐름 ──

export interface PracticeDeps {
  create: (body: PracticeCreateRequest) => Promise<PracticeCreateResponse>;
  renew: (practiceId: number) => Promise<PracticeUploadUrlResponse>;
  put: (upload: PracticeUploadUrlResponse, audio: Blob, practiceId: number) => Promise<void>;
  analyze: (practiceId: number) => Promise<PracticeView>;
}

export interface PracticeInput {
  messageId: string;
  line: string;
  audio: Blob;
  practiceId: number | null; // 업로드·분석을 다시 시도할 때 그 연습 ID (새로 만들지 않음)
  uploaded?: boolean; // 이미 올린 녹음이면 true → 올리기를 건너뛰고 분석 접수만 다시 (#337 승민 님 3)
}

export type PracticeOutcome =
  | { kind: 'invalid'; message: string }
  | { kind: 'limit'; lock: PracticeLock; message: string } // lock = 서버가 알려 준 잠금 이유
  | { kind: 'error'; message: string; practiceId: number | null }
  | { kind: 'uploadFailed'; practiceId: number; message: string }
  | { kind: 'busy'; practiceId: number; message: string } // 올린 뒤 분석 접수가 실패 — 같은 연습 ID로 분석만 다시
  | { kind: 'analyzing'; practiceId: number }
  | { kind: 'done'; practiceId: number }
  | { kind: 'failed'; practiceId: number };

// 더 연습할 수 없다는 서버 오류 → 잠금 이유. 완료 3번(PRACTICE_LIMIT) / 만들기 10번(PRACTICE_TRY_LIMIT). 둘 다 다시 시도해도 안 풀림
const LIMIT_LOCKS = new Map<string, PracticeLock>([
  ['PRACTICE_LIMIT', 'done'],
  ['PRACTICE_TRY_LIMIT', 'tries'],
]);

function limitOf(error: unknown): PracticeLock | null {
  if (!(error instanceof ApiError) || error.code === null) return null;
  return LIMIT_LOCKS.get(error.code) ?? null;
}

function messageOf(error: unknown, fallback: string): string {
  return error instanceof Error && error.message !== '' ? error.message : fallback;
}

// 올리기 — 서명 만료(403)면 주소를 다시 받아 한 번 더
async function upload(
  deps: PracticeDeps,
  practiceId: number,
  first: PracticeUploadUrlResponse,
  audio: Blob,
): Promise<void> {
  try {
    await deps.put(first, audio, practiceId);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 403) throw error;
    await deps.put(await deps.renew(practiceId), audio, practiceId);
  }
}

export async function submitPractice(
  deps: PracticeDeps,
  input: PracticeInput,
): Promise<PracticeOutcome> {
  const line = input.line.trim();
  if (line.length === 0 || line.length > MAX_LINE_LENGTH) {
    return { kind: 'invalid', message: `읽을 대사는 1~${MAX_LINE_LENGTH}자로 적어 주세요` };
  }
  const contentType = audioContentType(input.audio.type);
  if (contentType === null || input.audio.size === 0) {
    return { kind: 'invalid', message: '이 브라우저의 녹음 형식은 올릴 수 없어요' };
  }

  // 이미 올린 녹음이면 분석 접수만 다시
  if (input.practiceId !== null && input.uploaded === true) {
    return analyzeStep(deps, input.practiceId);
  }

  // ① 만들기 (다시 시도면 그 연습의 주소를 다시 받음)
  let practiceId: number;
  let first: PracticeUploadUrlResponse;
  try {
    if (input.practiceId === null) {
      const created = await deps.create({
        messageId: input.messageId,
        line,
        contentType,
        sizeBytes: input.audio.size,
      });
      practiceId = created.practiceId;
      first = created;
    } else {
      practiceId = input.practiceId;
      first = await deps.renew(practiceId);
    }
  } catch (error) {
    const lock = limitOf(error);
    if (lock !== null) {
      return { kind: 'limit', lock, message: messageOf(error, '더 연습할 수 없어요') };
    }
    return {
      kind: 'error',
      message: messageOf(error, '연습을 시작하지 못했어요'),
      practiceId: input.practiceId,
    };
  }

  // ② 올리기 — 실패하면 분석을 부르지 않음 (횟수 안 셈)
  try {
    await upload(deps, practiceId, first, input.audio);
  } catch (error) {
    return {
      kind: 'uploadFailed',
      practiceId,
      message: messageOf(error, '녹음을 올리지 못했어요'),
    };
  }

  return analyzeStep(deps, practiceId);
}

// ③ 분석 접수 — 세 번 다 끝났으면(409 PRACTICE_LIMIT) 잠금, 그 밖의 실패(엔진 503 · 계정 슬롯 429 ANALYSIS_QUEUE_FULL ·
// 연결 끊김 등)는 녹음이 이미 올라가 있어서 같은 연습 ID로 분석만 다시 시도함 (새 연습을 만들지 않음, #337 승민 님 3·4)
async function analyzeStep(deps: PracticeDeps, practiceId: number): Promise<PracticeOutcome> {
  try {
    const view = await deps.analyze(practiceId);
    if (view.status === 'DONE') return { kind: 'done', practiceId };
    if (view.status === 'FAILED') return { kind: 'failed', practiceId };
    return { kind: 'analyzing', practiceId };
  } catch (error) {
    const lock = limitOf(error);
    if (lock !== null) {
      return { kind: 'limit', lock, message: messageOf(error, '더 연습할 수 없어요') };
    }
    return { kind: 'busy', practiceId, message: messageOf(error, '분석을 시작하지 못했어요') };
  }
}

// ── 목록 ──

export function completedOf(practices: PracticeView[]): number {
  const done = practices.filter((practice) => practice.status === 'DONE').length;
  return Math.max(done, ...practices.map((practice) => practice.completedCount), 0);
}

// 더 연습할 수 없는 이유. 서버와 같은 순서로 완료 3번을 먼저 봄
// tries = 만든 횟수가 10번 (연습 번호는 지우지 않아 빈틈없이 늘어서 가장 큰 번호 = 만든 수)
export type PracticeLock = 'done' | 'tries';

export function lockOf(practices: PracticeView[]): PracticeLock | null {
  if (completedOf(practices) >= MAX_PRACTICE_DONE) return 'done';
  const lastTry = Math.max(0, ...practices.map((practice) => practice.tryNo));
  return lastTry >= MAX_PRACTICE_TRIES ? 'tries' : null;
}

// 지금 문장의 잠금 — 목록으로 안 보여도 서버가 한도 응답으로 확정했으면(known) 잠금 (#364 지원 님 3)
// 예: 이 탭에 9번 목록이 캐시된 사이 다른 탭이 10번째를 만들고, 이 탭의 만들기가 409를 받은 뒤 목록 다시 받기도 실패한 때
// 어느 쪽이든 완료 3번(done)이면 그 이유가 먼저 — 서버도 완료 3번을 먼저 봄 (#365 지원 님 P3)
export function currentLock(
  practices: PracticeView[],
  known: PracticeLock | null,
): PracticeLock | null {
  const fromList = lockOf(practices);
  if (fromList === 'done' || known === 'done') return 'done';
  return fromList ?? known;
}

// 한도 응답을 보관할 때 — 완료 3번(done)은 만들기 10번(tries)으로 덮지 않음
export function strongerLock(
  known: PracticeLock | null | undefined,
  next: PracticeLock,
): PracticeLock {
  return known === 'done' ? 'done' : next;
}

export function isLocked(practices: PracticeView[]): boolean {
  return lockOf(practices) !== null;
}

// 같은 연습 ID로 다시 보낼 수 있는 결과 — 새로 만들지 않아 횟수를 안 씀 (#364 지원 님)
// 업로드 실패 · 이미 만든 연습의 주소 다시 받기 실패(error + practiceId)는 올리기부터, 엔진 바쁨(busy)은 분석 접수만
export interface PracticeRetry {
  practiceId: number;
  uploaded: boolean;
}

export function retryOf(outcome: PracticeOutcome | null): PracticeRetry | null {
  if (outcome === null) return null;
  if (outcome.kind === 'uploadFailed') return { practiceId: outcome.practiceId, uploaded: false };
  if (outcome.kind === 'busy') return { practiceId: outcome.practiceId, uploaded: true };
  if (outcome.kind === 'error' && outcome.practiceId !== null) {
    return { practiceId: outcome.practiceId, uploaded: false };
  }
  return null;
}

// 녹음 칸에 무엇을 보일지 — lock: 잠금 문구만 / retryOnly: '같은 녹음으로 다시 시도'만 / open: 평소대로
// 만들기 10번으로 잠겨도 방금 만든 연습을 같은 녹음으로 다시 보내는 건 남김. 이때 '다시 녹음'은 숨김
// (누르면 녹음과 다시 시도 정보가 비워져 바로 잠겨서 그 녹음을 다시 보낼 길이 없어짐, #364 지원 님)
export type RecordView = 'lock' | 'retryOnly' | 'open';

export function recordView(
  lock: PracticeLock | null,
  retry: PracticeRetry | null,
  hasAudio: boolean,
): RecordView {
  if (lock === 'done') return 'lock';
  if (lock === 'tries') return retry !== null && hasAudio ? 'retryOnly' : 'lock';
  return 'open';
}

// 잠금 칸 문구. 만들기 10번은 끝난 결과가 없을 수도 있어서 그때는 '아래 결과' 말을 빼요
export function lockText(lock: PracticeLock, hasResult: boolean): string {
  const head =
    lock === 'done'
      ? `이 문장은 ${MAX_PRACTICE_DONE}번 다 연습했어요.`
      : '이 문장은 이 회차에서 더 연습할 수 없어요. 새 리허설 회차에서 다시 연습해 주세요.';
  return hasResult ? `${head} 아래에서 결과를 다시 볼 수 있어요.` : head;
}

export function latestDone(practices: PracticeView[]): PracticeView | null {
  const done = practices
    .filter((practice) => practice.status === 'DONE' && practice.result !== null)
    .sort((a, b) => a.tryNo - b.tryNo);
  return done.at(-1) ?? null;
}

export function isAnalyzing(practices: PracticeView[]): boolean {
  return practices.some((practice) => practice.status === 'ANALYZING');
}

// ── 결과 비교표 ──

export function checkText(check: PracticeTextCheck): string {
  if (check.ok === null) return '판단 보류 (근거가 부족하거나 음성이 불명확해요)';
  if (check.ok) return '그대로 말했어요';
  const parts = [
    check.missing.length > 0 ? `빠짐: ${check.missing.join(', ')}` : null,
    check.changed.length > 0 ? `바뀜: ${check.changed.join(', ')}` : null,
  ].filter((part) => part !== null);
  return parts.length > 0 ? parts.join(' · ') : '다르게 말했어요';
}

function sec(value: number): string {
  return `${Math.round(value * 10) / 10}초`;
}

export function pauseText(result: PracticeResult): string {
  const { status, originalSec, currentSec, deltaSec } = result.pauseComparison;
  if (status === 'COMPARABLE' && originalSec !== null && currentSec !== null) {
    const delta = deltaSec ?? currentSec - originalSec;
    const sign = delta > 0 ? '+' : delta < 0 ? '−' : '±';
    return `원래 ${sec(originalSec)} → 이번 ${sec(currentSec)} (${sign}${sec(Math.abs(delta))})`;
  }
  if (status === 'NO_COMMON_BOUNDARY') {
    // 한쪽 경계만 있으면 차이 없이 잴 수 있었던 초만
    const parts = [
      originalSec === null ? null : `원래 ${sec(originalSec)}`,
      currentSec === null ? null : `이번 ${sec(currentSec)}`,
    ].filter((part) => part !== null);
    return ['원래와 같은 경계 없음', ...parts].join(' · ');
  }
  return '원래와 비교할 수 없어요';
}

function rate(value: number): string {
  return `${Math.round(value * 10) / 10}`;
}

export function rateText(result: PracticeResult): string {
  const original = result.original?.rateSps ?? null;
  const current = result.rateSps;
  if (original !== null && current !== null) {
    return `원래 ${rate(original)} → 이번 ${rate(current)} 음절/초`;
  }
  if (current !== null) return `이번 ${rate(current)} 음절/초`;
  if (original !== null) return `원래 ${rate(original)} 음절/초`;
  return '재지 못했어요';
}

// ── 원래 장면 (①) ──

export interface OriginalSegment {
  quote: string;
  t0: number;
  t1: number | null; // 끝 시각을 모르면 null → 멈추지 않고 재생
}

// 원래 회차의 같은 메시지 구간 — 끝난 연습이 있으면 그 original, 아직 없으면 리포트(문장 단서 구간 · 메시지 판정의 말한 문장)
// 둘 다 시각이나 인용이 없으면 null → 화면은 이 칸을 숨김 (꾸며 넣지 않음)
export function originalSegment(
  practices: PracticeView[],
  report: ReportWithScenes,
  messageId: string,
): OriginalSegment | null {
  // 끝난 연습이 있으면 그 결과를 따름 — 엔진이 시각·인용을 못 찾아 original이 null이면 칸을 숨김 (C6, #337 승민 님 5)
  const done = latestDone(practices);
  if (done?.result != null) {
    const original = done.result.original;
    return original === null ? null : { quote: original.quote, t0: original.t0, t1: original.t1 };
  }
  const delivered = report.evidence.messages?.delivered.find((message) => message.id === messageId);
  const emphasis = report.scenes?.emphasis.find((row) => row.messageId === messageId);
  const quote = delivered?.quote ?? null;
  const t0 = emphasis?.t0 ?? delivered?.startSec ?? null;
  if (quote === null || t0 === null) return null;
  return { quote, t0, t1: emphasis?.t1 ?? null };
}
