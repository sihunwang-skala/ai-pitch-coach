// 이 문장 다시 말하기(부분 연습) 개발용 가짜 데이터 — 작업 명세 C6와 같은 모양
// 메모리에만 들고 있어서 새로고침하면 처음으로 돌아감
// 분석은 목록을 두 번 물으면 끝남. 대사에 '실패'가 들어 있으면 분석 실패(FAILED, 횟수 안 셈)
// 받아 적기는 읽을 대사를 그대로 읽었다고 침. 원문 조건은 메시지 글이 대사에 그대로 있는지로 대신함
import { ApiError } from '@/api/client';
import type {
  PracticeAudioResponse,
  PracticeCreateRequest,
  PracticeCreateResponse,
  PracticeResult,
  PracticeUploadUrlResponse,
  PracticeView,
} from '@/types/api';
import { MOCK_REPORT } from './attempts';

const MAX_DONE = 3;
const MAX_TRIES = 10; // 만들기 상한 (안 올림·실패 포함, #359)
const POLLS_UNTIL_DONE = 2;

interface MockPractice {
  view: PracticeView;
  uploaded: Blob | null;
  polls: number;
}

const practices = new Map<number, MockPractice>();
let nextId = 1;

function delay<T>(value: T, ms = 300): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), ms));
}

function sameMessage(attemptId: number, messageId: string): MockPractice[] {
  return [...practices.values()]
    .filter((item) => item.view.attemptId === attemptId && item.view.messageId === messageId)
    .sort((a, b) => a.view.tryNo - b.view.tryNo);
}

function doneCount(attemptId: number, messageId: string): number {
  return sameMessage(attemptId, messageId).filter((item) => item.view.status === 'DONE').length;
}

function uploadUrl(practiceId: number): PracticeUploadUrlResponse {
  return {
    uploadUrl: `mock://practices/${practiceId}`,
    headers: { 'Content-Type': 'audio/webm' },
    expiresAt: new Date(Date.now() + 10 * 60 * 1000).toISOString(),
  };
}

function messageTextOf(messageId: string): string | null {
  const messages = MOCK_REPORT.evidence.messages;
  if (messages === null) return null;
  return (
    [...messages.delivered, ...messages.missed].find((item) => item.id === messageId)?.text ?? null
  );
}

function resultFor(view: PracticeView): PracticeResult {
  const messageText = messageTextOf(view.messageId);
  const keepsSource = messageText === null ? null : view.line.includes(messageText);
  const delivered = MOCK_REPORT.evidence.messages?.delivered.find(
    (item) => item.id === view.messageId,
  );
  const original =
    delivered?.startSec == null || delivered.quote === null
      ? null
      : {
          quote: delivered.quote,
          t0: delivered.startSec,
          t1: delivered.startSec + 5,
          rateSps: 6.1,
          pauses: [{ afterText: delivered.quote, sec: 0.2 }],
        };
  // 두 번째 시도부터는 원래와 같은 경계가 없다고 침 — '같은 경계 없음' 화면을 보려고
  const comparable = original !== null && view.tryNo === 1;
  return {
    saidText: view.line,
    durationSec: Math.min(60, Math.max(3, view.line.length / 6)),
    content: {
      ok: keepsSource,
      missing: keepsSource === false && messageText !== null ? [messageText] : [],
      changed: [],
    },
    lineCheck: { ok: true, missing: [], changed: [] },
    pauseComparison: comparable
      ? { status: 'COMPARABLE', originalSec: 0.2, currentSec: 0.7, deltaSec: 0.5 }
      : original === null
        ? { status: 'UNAVAILABLE', originalSec: null, currentSec: null, deltaSec: null }
        : { status: 'NO_COMMON_BOUNDARY', originalSec: null, currentSec: 0.7, deltaSec: null },
    pauses: [{ afterText: view.line.slice(0, 12), sec: 0.7 }],
    rateSps: 5.2,
    gesture: 'NOT_MEASURED',
    original,
  };
}

export function mockCreatePractice(
  attemptId: number,
  body: PracticeCreateRequest,
): Promise<PracticeCreateResponse> {
  const line = body.line.trim();
  if (line.length === 0 || line.length > 300) {
    return Promise.reject(new ApiError(400, 'INVALID_INPUT', '읽을 대사는 1~300자로 적어 주세요'));
  }
  if (body.sizeBytes <= 0 || body.sizeBytes > 10 * 1024 * 1024) {
    return Promise.reject(
      new ApiError(400, 'PRACTICE_AUDIO_INVALID', '녹음 파일은 10MB까지 올릴 수 있어요'),
    );
  }
  if (doneCount(attemptId, body.messageId) >= MAX_DONE) {
    return Promise.reject(
      new ApiError(409, 'PRACTICE_LIMIT', '이 문장은 세 번까지 다시 말해 볼 수 있어요'),
    );
  }
  const tryNo = sameMessage(attemptId, body.messageId).length + 1;
  if (tryNo > MAX_TRIES) {
    return Promise.reject(
      new ApiError(
        409,
        'PRACTICE_TRY_LIMIT',
        '이 문장은 이 회차에서 더 연습할 수 없어요. 새 리허설 회차에서 다시 연습해 주세요',
      ),
    );
  }
  const practiceId = nextId++;
  const view: PracticeView = {
    practiceId,
    attemptId,
    messageId: body.messageId,
    tryNo,
    completedCount: doneCount(attemptId, body.messageId),
    line,
    status: 'UPLOADING',
    failReason: null,
    createdAt: new Date().toISOString().slice(0, 19),
    result: null,
  };
  practices.set(practiceId, { view, uploaded: null, polls: 0 });
  return delay({
    practiceId,
    tryNo,
    completedCount: view.completedCount,
    ...uploadUrl(practiceId),
  });
}

export function mockRenewPracticeUploadUrl(practiceId: number): Promise<PracticeUploadUrlResponse> {
  const item = practices.get(practiceId);
  if (item === undefined) {
    return Promise.reject(new ApiError(404, 'PRACTICE_NOT_FOUND', '연습을 찾을 수 없어요'));
  }
  return delay(uploadUrl(practiceId));
}

export function mockPutPracticeAudio(practiceId: number, audio: Blob): Promise<void> {
  const item = practices.get(practiceId);
  if (item !== undefined) item.uploaded = audio;
  return delay(undefined);
}

export function mockAnalyzePractice(practiceId: number): Promise<PracticeView> {
  const item = practices.get(practiceId);
  if (item === undefined) {
    return Promise.reject(new ApiError(404, 'PRACTICE_NOT_FOUND', '연습을 찾을 수 없어요'));
  }
  if (item.view.status === 'DONE' || item.view.status === 'ANALYZING') return delay(item.view);
  if (item.uploaded === null) {
    return Promise.reject(
      new ApiError(409, 'PRACTICE_AUDIO_NOT_UPLOADED', '녹음이 아직 올라가지 않았어요'),
    );
  }
  item.view = { ...item.view, status: 'ANALYZING' };
  item.polls = 0;
  return delay(item.view);
}

export function mockGetPractices(attemptId: number, messageId: string): Promise<PracticeView[]> {
  for (const item of sameMessage(attemptId, messageId)) {
    if (item.view.status !== 'ANALYZING') continue;
    item.polls += 1;
    if (item.polls < POLLS_UNTIL_DONE) continue;
    item.view = item.view.line.includes('실패')
      ? { ...item.view, status: 'FAILED', failReason: 'AUDIO_UNCLEAR' }
      : { ...item.view, status: 'DONE', result: resultFor(item.view) };
  }
  const completed = doneCount(attemptId, messageId);
  return delay(
    sameMessage(attemptId, messageId).map((item) => ({ ...item.view, completedCount: completed })),
  );
}

export function mockGetPracticeAudio(practiceId: number): Promise<PracticeAudioResponse> {
  const item = practices.get(practiceId);
  if (item === undefined || item.uploaded === null) {
    return Promise.reject(new ApiError(404, 'PRACTICE_NOT_FOUND', '녹음을 찾을 수 없어요'));
  }
  return delay({ url: URL.createObjectURL(item.uploaded) });
}
