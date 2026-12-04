// src/queries/attempts.test.ts — 영상 올리기·분석 시작이 실패했을 때 회차를 남길지 지울지 (#139·#151 지원 님 · 승민 님)
// 서버 호출(api/attempts, api/videos)은 가짜로 바꾸고, 어떤 호출이 몇 번·어떤 순서로 불렸는지로 확인
// 남김 = 회차·영상을 지우지 않고 '분석 다시 시작' 정보를 줌 / 지움 = cancelAttempt(DELETE)를 부르고 원래 오류를 그대로 던짐
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  cancelAttempt,
  createAttempt,
  getAttemptStatus,
  startAnalysis,
  saveRecording,
} from '@/api/attempts';
import { ApiError, FALLBACK_MESSAGE } from '@/api/client';
import { completeVideoUpload, putVideoToS3, requestVideoUpload } from '@/api/videos';
import type { AttemptStatusResponse } from '@/types/api';
import {
  AnalysisStartError,
  RecordingUploadError,
  getAnalysisRestart,
  restartAnalysis,
  submitRehearsal,
  type AnalysisRestart,
} from './attempts';

vi.mock('@/api/attempts', () => ({
  cancelAttempt: vi.fn(),
  createAttempt: vi.fn(),
  getAttempts: vi.fn(),
  getAttemptStatus: vi.fn(),
  startAnalysis: vi.fn(),
  saveRecording: vi.fn(),
}));
vi.mock('@/api/videos', () => ({
  completeVideoUpload: vi.fn(),
  putVideoToS3: vi.fn(),
  requestVideoUpload: vi.fn(),
}));

const PROPOSAL_ID = 1;
const ATTEMPT_ID = 5;
const VIDEO_ID = 12;

function attemptStatus(status: AttemptStatusResponse['status']): AttemptStatusResponse {
  return { attemptId: ATTEMPT_ID, attemptNo: 3, status, failReason: null, stage: null };
}

// 서버가 우리 오류 본문 { code, message }로 답한 실패
const coded = (status: number, code: string) => new ApiError(status, code, `${code} 문장`);
// 본문이 우리 모양이 아님(Ingress·프록시가 직접 준 HTML 502·504 등) — client.ts는 code null + 공통 문구로 만듦
const bodiless = (status: number) => new ApiError(status, null, FALLBACK_MESSAGE);
// 응답을 받기 전에 연결이 끊김 — fetch는 ApiError가 아니라 TypeError로 reject
const networkDown = () => new TypeError('Failed to fetch');

const input = {
  externalAiConsent: true,
  source: 'UPLOAD' as const,
  video: new Blob(['video']),
  fileName: 'a.mp4',
  contentType: 'video/mp4',
  timeline: new Blob(['{}']),
};

// 다시 해 볼 수 있어서 회차를 남기는 분석 시작 실패 (다시 시작할 때 분석 시작만 다시)
const KEEP_ON_START: Array<[string, () => unknown]> = [
  ['409 ANALYSIS_START_RETRY (접수 확정이 늦음, #153)', () => coded(409, 'ANALYSIS_START_RETRY')],
  ['429 ANALYSIS_QUEUE_FULL', () => coded(429, 'ANALYSIS_QUEUE_FULL')],
  ['429 DOCUMENT_PROCESSING_BUSY', () => coded(429, 'DOCUMENT_PROCESSING_BUSY')],
  ['429 MULTIPART_UPLOAD_BUSY', () => coded(429, 'MULTIPART_UPLOAD_BUSY')],
  ['502 ENGINE_UNAVAILABLE', () => coded(502, 'ENGINE_UNAVAILABLE')],
  ['503 ENGINE_BUSY', () => coded(503, 'ENGINE_BUSY')],
  ['504 ENGINE_TIMEOUT', () => coded(504, 'ENGINE_TIMEOUT')],
  ['502 STORAGE_UNAVAILABLE', () => coded(502, 'STORAGE_UNAVAILABLE')],
  ['500 INTERNAL_ERROR', () => coded(500, 'INTERNAL_ERROR')],
  ['본문 없는 502 (프록시)', () => bodiless(502)],
  ['본문 없는 503 (프록시)', () => bodiless(503)],
  ['본문 없는 504 (Ingress HTML)', () => bodiless(504)],
  ['연결 끊김 (fetch reject)', networkDown],
];

// 다시 해도 안 돼서 예전처럼 회차를 지우는 분석 시작 실패
const DROP_ON_START: Array<[string, () => unknown]> = [
  ['409 ATTEMPT_INVALID_STATUS', () => coded(409, 'ATTEMPT_INVALID_STATUS')],
  ['409 다른 코드 (ATTEMPT_CREATE_CONFLICT)', () => coded(409, 'ATTEMPT_CREATE_CONFLICT')],
  ['429 ANALYSIS_DAILY_LIMIT', () => coded(429, 'ANALYSIS_DAILY_LIMIT')],
  ['404 VIDEO_NOT_FOUND', () => coded(404, 'VIDEO_NOT_FOUND')],
  ['본문 없는 413 (코드 없는 4xx)', () => bodiless(413)],
];

// 업로드 완료 확인 실패 중 회차를 남기는 것 (다시 시작할 때 완료 확인부터)
const KEEP_ON_COMPLETE: Array<[string, () => unknown]> = [
  ['연결 끊김 (fetch reject)', networkDown],
  ['본문 없는 502 (프록시)', () => bodiless(502)],
  ['본문 없는 504 (Ingress HTML)', () => bodiless(504)],
  ['502 STORAGE_UNAVAILABLE', () => coded(502, 'STORAGE_UNAVAILABLE')],
];

// 업로드 완료 확인 실패 중 회차를 지우는 것 (영상이 없어서 다시 올려야 함)
const DROP_ON_COMPLETE: Array<[string, () => unknown]> = [
  [
    '409 VIDEO_UPLOAD_INCOMPLETE (영상이 저장소에 없음)',
    () => coded(409, 'VIDEO_UPLOAD_INCOMPLETE'),
  ],
  ['404 VIDEO_NOT_FOUND', () => coded(404, 'VIDEO_NOT_FOUND')],
];

// 실패하면 그 오류를, 성공하면 결과를 돌려줌 (expect로 둘 다 보려고)
function settle<T>(promise: Promise<T>): Promise<T | unknown> {
  return promise.catch((caught: unknown) => caught);
}

// 처음 올릴 때 분석 시작이 error로 실패한 뒤 남은 다시 시작 정보
async function keptAfterStartFails(error: unknown): Promise<AnalysisRestart> {
  vi.mocked(startAnalysis).mockRejectedValueOnce(error);
  const restart = getAnalysisRestart(await settle(submitRehearsal(PROPOSAL_ID, input)));
  if (restart === null) throw new Error('다시 시작 정보가 없음');
  return restart;
}

// 처음 올릴 때 쓴 호출 수를 지움 → 이 뒤로는 '분석 다시 시작'에서 불린 것만 셈
function clearCalls() {
  for (const fn of [
    createAttempt,
    requestVideoUpload,
    putVideoToS3,
    completeVideoUpload,
    startAnalysis,
    getAttemptStatus,
    cancelAttempt,
  ]) {
    vi.mocked(fn).mockClear();
  }
}

// 다시 시작이 회차 만들기·영상 다시 올리기·회차 지우기를 하나도 안 했는지
function expectNoDeleteNoReupload() {
  expect(cancelAttempt).not.toHaveBeenCalled();
  expect(createAttempt).not.toHaveBeenCalled();
  expect(requestVideoUpload).not.toHaveBeenCalled();
  expect(putVideoToS3).not.toHaveBeenCalled();
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(createAttempt).mockResolvedValue(attemptStatus('UPLOADING'));
  vi.mocked(requestVideoUpload).mockResolvedValue({
    videoId: VIDEO_ID,
    uploadUrl: 'https://s3.example/put',
    headers: {},
    expiresAt: '2026-12-01T10:15:00',
  });
  vi.mocked(putVideoToS3).mockResolvedValue(undefined);
  vi.mocked(completeVideoUpload).mockResolvedValue({
    videoId: VIDEO_ID,
    status: 'UPLOADED',
    sizeBytes: 5,
  });
  vi.mocked(startAnalysis).mockResolvedValue(attemptStatus('ANALYZING'));
  vi.mocked(cancelAttempt).mockResolvedValue(undefined);
});

describe('처음 올리기', () => {
  it('기본 녹화는 S3 완료 후 감지 결과만 저장한다', async () => {
    vi.mocked(saveRecording).mockResolvedValue(attemptStatus('UPLOADING'));
    await submitRehearsal(PROPOSAL_ID, {
      ...input,
      source: 'RECORDING',
      externalAiConsent: undefined,
    });
    expect(putVideoToS3).toHaveBeenCalledOnce();
    expect(completeVideoUpload).toHaveBeenCalledWith(VIDEO_ID);
    expect(saveRecording).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID, VIDEO_ID, input.timeline);
    expect(startAnalysis).not.toHaveBeenCalled();
  });

  it('보관 중 지표가 거절되어도 이미 올라간 영상은 남긴다', async () => {
    vi.mocked(saveRecording).mockRejectedValue(coded(400, 'INVALID_INPUT'));
    await expect(
      submitRehearsal(PROPOSAL_ID, { ...input, externalAiConsent: false }),
    ).rejects.toThrow('영상은 저장');
    expect(cancelAttempt).not.toHaveBeenCalled();
    expect(startAnalysis).not.toHaveBeenCalled();
  });

  it('저장 전용 회차의 완료 확인을 다시 시도해도 분석은 시작하지 않는다', async () => {
    vi.mocked(completeVideoUpload).mockRejectedValueOnce(networkDown());
    const retry = getAnalysisRestart(
      await settle(submitRehearsal(PROPOSAL_ID, { ...input, externalAiConsent: false })),
    );
    await restartAnalysis(PROPOSAL_ID, retry!);
    expect(saveRecording).toHaveBeenCalledOnce();
    expect(startAnalysis).not.toHaveBeenCalled();
  });

  it('잘 되면 회차 만들기 → 업로드 주소 → S3 PUT → 업로드 완료 → 분석 시작 순서로 한 번씩 부르고 지우지 않음', async () => {
    await expect(submitRehearsal(PROPOSAL_ID, input)).resolves.toMatchObject({
      status: 'ANALYZING',
    });

    const order = [
      createAttempt,
      requestVideoUpload,
      putVideoToS3,
      completeVideoUpload,
      startAnalysis,
    ].map((fn) => {
      expect(fn).toHaveBeenCalledTimes(1);
      return vi.mocked(fn).mock.invocationCallOrder[0];
    });
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(startAnalysis).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID, VIDEO_ID, input.timeline);
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it('S3 PUT이 실패하면(영상이 안 올라감) 회차를 지움', async () => {
    const error = networkDown();
    vi.mocked(putVideoToS3).mockRejectedValueOnce(error);

    expect(await settle(submitRehearsal(PROPOSAL_ID, input))).toBe(error);
    expect(completeVideoUpload).not.toHaveBeenCalled();
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it.each(KEEP_ON_START)(
    '분석 시작이 %s면 회차를 남기고 시작만 다시 할 정보를 줌',
    async (_, make) => {
      const restart = await keptAfterStartFails(make());

      expect(restart).toEqual({
        attemptId: ATTEMPT_ID,
        videoId: VIDEO_ID,
        timeline: input.timeline,
        checkUpload: false,
      });
      expect(cancelAttempt).not.toHaveBeenCalled();
    },
  );

  it('분석 시작이 409 VIDEO_NOT_UPLOADED면 회차를 남기고 다시 할 때 업로드 완료 확인부터', async () => {
    const restart = await keptAfterStartFails(coded(409, 'VIDEO_NOT_UPLOADED'));

    expect(restart.checkUpload).toBe(true);
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it.each(DROP_ON_START)('분석 시작이 %s면 회차를 지우고 원래 오류를 던짐', async (_, make) => {
    const error = make();
    vi.mocked(startAnalysis).mockRejectedValueOnce(error);

    const failure = await settle(submitRehearsal(PROPOSAL_ID, input));

    expect(failure).toBe(error);
    expect(getAnalysisRestart(failure)).toBeNull();
    expect(cancelAttempt).toHaveBeenCalledTimes(1);
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it.each(KEEP_ON_COMPLETE)(
    '업로드 완료 확인이 %s면 회차를 남기고 다시 할 때 완료 확인부터',
    async (_, make) => {
      vi.mocked(completeVideoUpload).mockRejectedValueOnce(make());

      const restart = getAnalysisRestart(await settle(submitRehearsal(PROPOSAL_ID, input)));

      expect(restart).toMatchObject({
        attemptId: ATTEMPT_ID,
        videoId: VIDEO_ID,
        checkUpload: true,
      });
      expect(startAnalysis).not.toHaveBeenCalled();
      expect(cancelAttempt).not.toHaveBeenCalled();
    },
  );

  it.each(DROP_ON_COMPLETE)('업로드 완료 확인이 %s면 회차를 지움', async (_, make) => {
    const error = make();
    vi.mocked(completeVideoUpload).mockRejectedValueOnce(error);

    expect(await settle(submitRehearsal(PROPOSAL_ID, input))).toBe(error);
    expect(startAnalysis).not.toHaveBeenCalled();
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it('남길 때 보여 줄 문장: 서버 문장은 그대로, 응답이 없거나 본문이 없으면 공통 문구', async () => {
    vi.mocked(startAnalysis).mockRejectedValueOnce(coded(429, 'ANALYSIS_QUEUE_FULL'));
    expect(await settle(submitRehearsal(PROPOSAL_ID, input))).toHaveProperty(
      'message',
      'ANALYSIS_QUEUE_FULL 문장',
    );

    vi.mocked(startAnalysis).mockRejectedValueOnce(networkDown());
    expect(await settle(submitRehearsal(PROPOSAL_ID, input))).toHaveProperty(
      'message',
      FALLBACK_MESSAGE,
    );

    vi.mocked(startAnalysis).mockRejectedValueOnce(bodiless(504));
    expect(await settle(submitRehearsal(PROPOSAL_ID, input))).toHaveProperty(
      'message',
      FALLBACK_MESSAGE,
    );
  });
});

describe('분석 다시 시작', () => {
  it('시작만 다시 할 때는 같은 회차·영상·timeline으로 분석 시작 한 번만 부름', async () => {
    const restart = await keptAfterStartFails(coded(409, 'ANALYSIS_START_RETRY'));
    clearCalls();

    await expect(restartAnalysis(PROPOSAL_ID, restart)).resolves.toMatchObject({
      status: 'ANALYZING',
    });
    expect(startAnalysis).toHaveBeenCalledTimes(1);
    expect(startAnalysis).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID, VIDEO_ID, input.timeline);
    expect(completeVideoUpload).not.toHaveBeenCalled();
    expect(getAttemptStatus).not.toHaveBeenCalled(); // 상태는 다시 시작 응답이 알려 줌 (#153)
    expectNoDeleteNoReupload();
  });

  it('VIDEO_NOT_UPLOADED 뒤에는 업로드 완료 확인을 먼저 한 다음 분석 시작', async () => {
    const restart = await keptAfterStartFails(coded(409, 'VIDEO_NOT_UPLOADED'));
    clearCalls();

    await expect(restartAnalysis(PROPOSAL_ID, restart)).resolves.toMatchObject({
      status: 'ANALYZING',
    });
    expect(completeVideoUpload).toHaveBeenCalledTimes(1);
    expect(completeVideoUpload).toHaveBeenCalledWith(VIDEO_ID);
    expect(startAnalysis).toHaveBeenCalledTimes(1);
    expect(vi.mocked(completeVideoUpload).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(startAnalysis).mock.invocationCallOrder[0],
    );
    expectNoDeleteNoReupload();
  });

  it('다른 요청이 잡고 있어 서버가 200 UPLOADING을 주면 그대로 돌려줌 (분석 중 창이 이어서 물음)', async () => {
    const restart = await keptAfterStartFails(coded(409, 'ANALYSIS_START_RETRY'));
    clearCalls();
    vi.mocked(startAnalysis).mockResolvedValueOnce(attemptStatus('UPLOADING'));

    await expect(restartAnalysis(PROPOSAL_ID, restart)).resolves.toMatchObject({
      status: 'UPLOADING',
    });
    expectNoDeleteNoReupload();
  });

  it.each(KEEP_ON_START)(
    '다시 시작한 분석 시작도 %s면 회차를 그대로 두고 다시 시작 정보를 다시 줌',
    async (_, make) => {
      const restart = await keptAfterStartFails(coded(429, 'ANALYSIS_QUEUE_FULL'));
      clearCalls();
      vi.mocked(startAnalysis).mockRejectedValueOnce(make());

      const failure = await settle(restartAnalysis(PROPOSAL_ID, restart));

      expect(failure).toBeInstanceOf(AnalysisStartError);
      expect(getAnalysisRestart(failure)).toEqual(restart);
      expectNoDeleteNoReupload();
    },
  );

  it.each(KEEP_ON_COMPLETE)(
    '다시 시작의 업로드 완료 확인이 %s면 회차를 두고 다음에도 완료 확인부터',
    async (_, make) => {
      const restart = await keptAfterStartFails(coded(409, 'VIDEO_NOT_UPLOADED'));
      clearCalls();
      vi.mocked(completeVideoUpload).mockRejectedValueOnce(make());

      const failure = await settle(restartAnalysis(PROPOSAL_ID, restart));

      expect(getAnalysisRestart(failure)).toEqual({ ...restart, checkUpload: true });
      expect(startAnalysis).not.toHaveBeenCalled();
      expectNoDeleteNoReupload();
    },
  );

  it.each(DROP_ON_COMPLETE)('다시 시작의 업로드 완료 확인이 %s면 회차를 지움', async (_, make) => {
    const restart = await keptAfterStartFails(coded(409, 'VIDEO_NOT_UPLOADED'));
    clearCalls();
    const error = make();
    vi.mocked(completeVideoUpload).mockRejectedValueOnce(error);

    expect(await settle(restartAnalysis(PROPOSAL_ID, restart))).toBe(error);
    expect(startAnalysis).not.toHaveBeenCalled();
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it.each(DROP_ON_START)('다시 시작한 분석 시작이 %s면 그때 회차를 지움', async (_, make) => {
    const restart = await keptAfterStartFails(coded(429, 'ANALYSIS_QUEUE_FULL'));
    clearCalls();
    const error = make();
    vi.mocked(startAnalysis).mockRejectedValueOnce(error);

    expect(await settle(restartAnalysis(PROPOSAL_ID, restart))).toBe(error);
    expect(cancelAttempt).toHaveBeenCalledTimes(1);
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it('연결이 계속 끊겨 여러 번 눌러도 지우지 않고, 다시 닿으면 같은 회차로 시작됨', async () => {
    let restart = await keptAfterStartFails(networkDown());
    clearCalls();

    for (const error of [networkDown(), bodiless(504), networkDown()]) {
      vi.mocked(startAnalysis).mockRejectedValueOnce(error);
      const next = getAnalysisRestart(await settle(restartAnalysis(PROPOSAL_ID, restart)));
      expect(next).toEqual(restart);
      if (next !== null) restart = next;
    }
    await expect(restartAnalysis(PROPOSAL_ID, restart)).resolves.toMatchObject({
      status: 'ANALYZING',
    });

    expect(startAnalysis).toHaveBeenCalledTimes(4);
    for (const call of vi.mocked(startAnalysis).mock.calls) {
      expect(call).toEqual([PROPOSAL_ID, ATTEMPT_ID, VIDEO_ID, input.timeline]);
    }
    expectNoDeleteNoReupload();
  });
});

describe('실시간 녹화본 재업로드', () => {
  const recording = {
    ...input,
    source: 'RECORDING' as const,
    video: new Blob(['recorded bytes'], { type: 'video/mp4;codecs=avc1' }),
    fileName: 'rehearsal.mp4',
    contentType: 'video/mp4',
    timeline: new Blob([
      JSON.stringify({ frames: [{ t: 1 }], live_caption: { live_id: 'take-A' } }),
    ]),
  };

  it('회차를 요청하기 전에 연결이 끊겨도 녹화본을 다시 올릴 수 있다', async () => {
    vi.mocked(createAttempt).mockRejectedValueOnce(networkDown());
    expect(await settle(submitRehearsal(PROPOSAL_ID, recording))).toBeInstanceOf(
      RecordingUploadError,
    );
    expect(cancelAttempt).not.toHaveBeenCalled();
    expect(putVideoToS3).not.toHaveBeenCalled();
    await submitRehearsal(PROPOSAL_ID, recording);
    expect(startAnalysis).toHaveBeenCalledTimes(1);
  });

  it('영상 업로드 한도에 걸리면 아직 올리지 않은 녹화본을 재시도할 수 있다', async () => {
    vi.mocked(requestVideoUpload).mockRejectedValueOnce(coded(429, 'VIDEO_UPLOAD_LIMIT'));

    expect(await settle(submitRehearsal(PROPOSAL_ID, recording))).toBeInstanceOf(RecordingUploadError);
    expect(putVideoToS3).not.toHaveBeenCalled();
    expect(cancelAttempt).toHaveBeenCalledTimes(1);

    await submitRehearsal(PROPOSAL_ID, recording);
    expect(putVideoToS3).toHaveBeenCalledTimes(1);
    expect(startAnalysis).toHaveBeenCalledTimes(1);
  });

  it('S3 연결이 끊기면 동일한 원본·타임라인으로 다시 올린 뒤 분석을 시작한다', async () => {
    vi.mocked(putVideoToS3).mockRejectedValueOnce(coded(0, 'S3_UPLOAD_FAILED'));
    const error = await settle(submitRehearsal(PROPOSAL_ID, recording));
    expect(error).toBeInstanceOf(RecordingUploadError);
    expect(getAnalysisRestart(error)).toBeNull();
    expect(startAnalysis).not.toHaveBeenCalled();
    await submitRehearsal(PROPOSAL_ID, recording);
    expect(cancelAttempt).toHaveBeenCalledTimes(1);
    expect(vi.mocked(putVideoToS3).mock.calls.map((args) => args[1])).toEqual([
      recording.video,
      recording.video,
    ]);
    expect(requestVideoUpload).toHaveBeenLastCalledWith(
      expect.objectContaining({ contentType: 'video/mp4', fileName: 'rehearsal.mp4' }),
    );
    expect(startAnalysis).toHaveBeenCalledWith(
      PROPOSAL_ID,
      ATTEMPT_ID,
      VIDEO_ID,
      recording.timeline,
    );
  });

  it('이전 회차 취소도 실패하면 정리가 확인되기 전까지 새 회차를 만들지 않는다', async () => {
    vi.mocked(putVideoToS3).mockRejectedValueOnce(coded(0, 'S3_UPLOAD_FAILED'));
    vi.mocked(cancelAttempt)
      .mockRejectedValueOnce(networkDown())
      .mockRejectedValueOnce(networkDown())
      .mockRejectedValueOnce(coded(404, 'ATTEMPT_NOT_FOUND'));
    const first = await settle(submitRehearsal(PROPOSAL_ID, recording));
    expect(first).toMatchObject({ cleanupAttemptId: ATTEMPT_ID });
    const retry = { ...recording, cleanupAttemptId: ATTEMPT_ID };
    expect(await settle(submitRehearsal(PROPOSAL_ID, retry))).toMatchObject({
      cleanupAttemptId: ATTEMPT_ID,
    });
    expect(createAttempt).toHaveBeenCalledTimes(1);
    await submitRehearsal(PROPOSAL_ID, retry);
    expect(createAttempt).toHaveBeenCalledTimes(2);
    expect(startAnalysis).toHaveBeenCalledTimes(1);
  });

  it('분석 접수 응답만 사라졌으면 새 업로드·회차 없이 기존 분석만 시작한다', async () => {
    vi.mocked(startAnalysis).mockRejectedValueOnce(networkDown());
    const retry = getAnalysisRestart(await settle(submitRehearsal(PROPOSAL_ID, recording)));
    expect(retry).toMatchObject({ checkUpload: false, recording: true });
    await restartAnalysis(PROPOSAL_ID, retry!);
    expect(createAttempt).toHaveBeenCalledTimes(1);
    expect(putVideoToS3).toHaveBeenCalledTimes(1);
    expect(startAnalysis).toHaveBeenCalledTimes(2);
  });

  it('완료 확인을 다시 했는데 실제 영상이 없으면 녹화본 재업로드로 돌아간다', async () => {
    vi.mocked(completeVideoUpload)
      .mockRejectedValueOnce(networkDown())
      .mockRejectedValueOnce(coded(409, 'VIDEO_UPLOAD_INCOMPLETE'));
    const retry = getAnalysisRestart(await settle(submitRehearsal(PROPOSAL_ID, recording)));
    expect(retry).toMatchObject({ checkUpload: true });
    expect(await settle(restartAnalysis(PROPOSAL_ID, retry!))).toBeInstanceOf(RecordingUploadError);
    expect(createAttempt).toHaveBeenCalledTimes(1);
    expect(startAnalysis).not.toHaveBeenCalled();
  });
});

it('개발 모드에서도 저장한 회차는 해당 제안에서 나중에 분석할 수 있다', async () => {
  const { mockCreateAttempt, mockSaveRecording, mockGetAttempts, mockStartAnalysis } =
    await import('@/mocks/attempts');
  const { attemptId } = await mockCreateAttempt('RECORDING', 901);
  await mockSaveRecording(attemptId, 913);
  expect(
    (await mockGetAttempts(901)).find((row) => row.attemptId === attemptId)?.savedVideoId,
  ).toBe(913);
  expect((await mockGetAttempts(902)).some((row) => row.attemptId === attemptId)).toBe(false);
  await mockStartAnalysis(attemptId);
  const row = (await mockGetAttempts(901)).find((item) => item.attemptId === attemptId);
  expect(row?.status).toBe('ANALYZING');
  expect(row?.savedVideoId).toBeUndefined();
});
