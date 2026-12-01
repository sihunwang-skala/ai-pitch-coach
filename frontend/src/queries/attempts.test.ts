// src/queries/attempts.test.ts — 영상 올리기·분석 시작이 실패했을 때 회차를 남길지 지울지 (#139·#151 지원 님)
// 서버 호출(api/attempts, api/videos)은 가짜로 바꾸고, 몇 번 불렸는지로 확인
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cancelAttempt, createAttempt, getAttemptStatus, startAnalysis } from '@/api/attempts';
import { ApiError, FALLBACK_MESSAGE } from '@/api/client';
import { completeVideoUpload, putVideoToS3, requestVideoUpload } from '@/api/videos';
import type { AttemptStatusResponse } from '@/types/api';
import {
  AnalysisStartError,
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

const conflict = (code: string) => new ApiError(409, code, `${code} 문장`);
const START_RETRY = conflict('ANALYSIS_START_RETRY');
const ATTEMPT_INVALID_STATUS = conflict('ATTEMPT_INVALID_STATUS');
const VIDEO_NOT_UPLOADED = conflict('VIDEO_NOT_UPLOADED');
const QUEUE_FULL = new ApiError(429, 'ANALYSIS_QUEUE_FULL', '분석이 밀려 있어요');
const DAILY_LIMIT = new ApiError(429, 'ANALYSIS_DAILY_LIMIT', '오늘 한도를 다 썼어요');
const ENGINE_UNAVAILABLE = new ApiError(502, 'ENGINE_UNAVAILABLE', '분석 엔진에 연결할 수 없어요');
const UPLOAD_INCOMPLETE = new ApiError(
  409,
  'VIDEO_UPLOAD_INCOMPLETE',
  '영상이 다 올라가지 않았어요',
);

// fetch가 응답을 받기 전에 연결이 끊기면 ApiError가 아니라 TypeError로 reject됨
const networkDown = () => new TypeError('Failed to fetch');

const input = {
  source: 'UPLOAD' as const,
  video: new Blob(['video']),
  fileName: 'a.mp4',
  contentType: 'video/mp4',
  timeline: new Blob(['{}']),
};

// 올리기가 끝난 뒤 분석 시작이 error로 실패한 상태를 만들고, 남은 다시 시작 정보를 꺼냄
async function failStartWith(error: ApiError): Promise<AnalysisRestart> {
  vi.mocked(startAnalysis).mockRejectedValueOnce(error);
  const failure = await submitRehearsal(PROPOSAL_ID, input).catch((caught: unknown) => caught);
  const restart = getAnalysisRestart(failure);
  if (restart === null) throw new Error('다시 시작 정보가 없음');
  return restart;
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
  vi.mocked(cancelAttempt).mockResolvedValue(undefined);
});

describe('영상 올린 뒤 분석 시작이 실패했을 때', () => {
  it('409 ANALYSIS_START_RETRY면 회차를 남기고, 업로드 확인 없이 시작만 다시 할 정보를 줌', async () => {
    const restart = await failStartWith(START_RETRY);

    expect(restart).toMatchObject({ attemptId: ATTEMPT_ID, videoId: VIDEO_ID, checkUpload: false });
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it('같은 409라도 ATTEMPT_INVALID_STATUS면 다시 시작하지 않고 회차를 지움', async () => {
    vi.mocked(startAnalysis).mockRejectedValueOnce(ATTEMPT_INVALID_STATUS);

    const failure = await submitRehearsal(PROPOSAL_ID, input).catch((caught: unknown) => caught);

    expect(failure).toBe(ATTEMPT_INVALID_STATUS);
    expect(getAnalysisRestart(failure)).toBeNull();
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it('엔진이 잠깐 안 닿으면(ENGINE_UNAVAILABLE) 회차를 남김', async () => {
    const restart = await failStartWith(ENGINE_UNAVAILABLE);

    expect(restart.checkUpload).toBe(false);
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it('409 VIDEO_NOT_UPLOADED면 회차를 남기고, 다시 할 때 업로드 확인부터 하게 함', async () => {
    const restart = await failStartWith(VIDEO_NOT_UPLOADED);

    expect(restart.checkUpload).toBe(true);
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it('429 ANALYSIS_QUEUE_FULL이면 회차를 남김', async () => {
    const restart = await failStartWith(QUEUE_FULL);

    expect(restart.checkUpload).toBe(false);
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it('업로드 완료 확인이 응답 없이 끊기면 회차를 남기고, 다시 할 때 완료 확인부터 하게 함', async () => {
    vi.mocked(completeVideoUpload).mockRejectedValueOnce(networkDown());

    const failure = await submitRehearsal(PROPOSAL_ID, input).catch((caught: unknown) => caught);

    expect(getAnalysisRestart(failure)).toMatchObject({ videoId: VIDEO_ID, checkUpload: true });
    expect(failure).toHaveProperty('message', FALLBACK_MESSAGE);
    expect(startAnalysis).not.toHaveBeenCalled();
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it('분석 시작이 응답 없이 끊기면 회차를 남김', async () => {
    vi.mocked(startAnalysis).mockRejectedValueOnce(networkDown());

    const failure = await submitRehearsal(PROPOSAL_ID, input).catch((caught: unknown) => caught);

    expect(getAnalysisRestart(failure)).toMatchObject({ videoId: VIDEO_ID, checkUpload: false });
    expect(cancelAttempt).not.toHaveBeenCalled();
  });

  it('업로드 완료 확인에서 영상이 저장소에 없으면(VIDEO_UPLOAD_INCOMPLETE) 회차를 지움', async () => {
    vi.mocked(completeVideoUpload).mockRejectedValueOnce(UPLOAD_INCOMPLETE);

    const failure = await submitRehearsal(PROPOSAL_ID, input).catch((caught: unknown) => caught);

    expect(failure).toBe(UPLOAD_INCOMPLETE);
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it('429 ANALYSIS_DAILY_LIMIT이면 예전처럼 회차를 지움', async () => {
    vi.mocked(startAnalysis).mockRejectedValueOnce(DAILY_LIMIT);

    const failure = await submitRehearsal(PROPOSAL_ID, input).catch((caught: unknown) => caught);

    expect(failure).toBe(DAILY_LIMIT);
    expect(getAnalysisRestart(failure)).toBeNull();
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it('다른 코드의 409면 다시 시작하지 않고 회차를 지움', async () => {
    const other = conflict('ATTEMPT_CREATE_CONFLICT');
    vi.mocked(startAnalysis).mockRejectedValueOnce(other);

    const failure = await submitRehearsal(PROPOSAL_ID, input).catch((caught: unknown) => caught);

    expect(getAnalysisRestart(failure)).toBeNull();
    expect(cancelAttempt).toHaveBeenCalledTimes(1);
  });
});

describe('분석 다시 시작', () => {
  // 처음 올릴 때 쓴 호출 수를 지우고, 다시 시작에서 불린 것만 셈
  async function restartAfter(error: ApiError) {
    const restart = await failStartWith(error);
    vi.mocked(createAttempt).mockClear();
    vi.mocked(requestVideoUpload).mockClear();
    vi.mocked(putVideoToS3).mockClear();
    vi.mocked(completeVideoUpload).mockClear();
    vi.mocked(startAnalysis).mockClear();
    vi.mocked(startAnalysis).mockResolvedValueOnce(attemptStatus('ANALYZING'));
    return restart;
  }

  function expectNoReupload() {
    expect(createAttempt).not.toHaveBeenCalled();
    expect(requestVideoUpload).not.toHaveBeenCalled();
    expect(putVideoToS3).not.toHaveBeenCalled();
    expect(cancelAttempt).not.toHaveBeenCalled();
    expect(getAttemptStatus).not.toHaveBeenCalled(); // 상태는 다시 시작 응답이 알려 줌(#153)
  }

  it('ANALYSIS_START_RETRY 뒤에는 업로드 확인 없이 같은 회차·영상으로 시작만 다시 부름', async () => {
    const restart = await restartAfter(START_RETRY);

    await expect(restartAnalysis(PROPOSAL_ID, restart)).resolves.toMatchObject({
      status: 'ANALYZING',
    });
    expect(completeVideoUpload).not.toHaveBeenCalled();
    expect(startAnalysis).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID, VIDEO_ID, input.timeline);
    expectNoReupload();
  });

  it('다시 시작했는데 다른 요청이 잡고 있어 서버가 UPLOADING을 주면 그대로 돌려줌(분석 중 창이 이어서 물음)', async () => {
    const restart = await restartAfter(START_RETRY);
    vi.mocked(startAnalysis).mockReset();
    vi.mocked(startAnalysis).mockResolvedValueOnce(attemptStatus('UPLOADING'));

    await expect(restartAnalysis(PROPOSAL_ID, restart)).resolves.toMatchObject({
      status: 'UPLOADING',
    });
    expectNoReupload();
  });

  it('VIDEO_NOT_UPLOADED 뒤에는 업로드 완료를 다시 확인한 다음 시작함', async () => {
    const restart = await restartAfter(VIDEO_NOT_UPLOADED);

    await expect(restartAnalysis(PROPOSAL_ID, restart)).resolves.toMatchObject({
      status: 'ANALYZING',
    });
    expect(completeVideoUpload).toHaveBeenCalledWith(VIDEO_ID);
    expect(vi.mocked(completeVideoUpload).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(startAnalysis).mock.invocationCallOrder[0],
    );
    expectNoReupload();
  });

  it('VIDEO_NOT_UPLOADED 뒤 업로드 확인에서 영상이 저장소에 없으면 회차를 지우고 그 문장을 보여 줌', async () => {
    const restart = await restartAfter(VIDEO_NOT_UPLOADED);
    vi.mocked(completeVideoUpload).mockRejectedValueOnce(UPLOAD_INCOMPLETE);

    const failure = await restartAnalysis(PROPOSAL_ID, restart).catch((caught: unknown) => caught);

    expect(failure).toBe(UPLOAD_INCOMPLETE);
    expect(startAnalysis).not.toHaveBeenCalled();
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });

  it('다시 시작에서 업로드 완료 확인이 응답 없이 끊기면 회차를 두고 다음에도 완료 확인부터', async () => {
    const restart = await restartAfter(VIDEO_NOT_UPLOADED);
    vi.mocked(completeVideoUpload).mockRejectedValueOnce(networkDown());

    const failure = await restartAnalysis(PROPOSAL_ID, restart).catch((caught: unknown) => caught);

    expect(getAnalysisRestart(failure)).toMatchObject({ videoId: VIDEO_ID, checkUpload: true });
    expect(startAnalysis).not.toHaveBeenCalled();
    expectNoReupload();
  });

  it('다시 시작에서 분석 시작이 응답 없이 끊기면 회차를 두고 같은 회차·영상으로 다시 할 정보를 줌', async () => {
    const restart = await restartAfter(START_RETRY);
    vi.mocked(startAnalysis).mockReset();
    vi.mocked(startAnalysis).mockRejectedValueOnce(networkDown());

    const failure = await restartAnalysis(PROPOSAL_ID, restart).catch((caught: unknown) => caught);

    expect(getAnalysisRestart(failure)).toMatchObject({
      attemptId: ATTEMPT_ID,
      videoId: VIDEO_ID,
      checkUpload: false,
    });
    expectNoReupload();
  });

  it('다시 시작도 대기열 초과면 회차를 그대로 두고 다시 시작 정보를 다시 줌', async () => {
    const restart = await restartAfter(QUEUE_FULL);
    vi.mocked(startAnalysis).mockReset();
    vi.mocked(startAnalysis).mockRejectedValueOnce(QUEUE_FULL);

    const failure = await restartAnalysis(PROPOSAL_ID, restart).catch((caught: unknown) => caught);

    expect(failure).toBeInstanceOf(AnalysisStartError);
    expect(getAnalysisRestart(failure)).toMatchObject({ attemptId: ATTEMPT_ID, videoId: VIDEO_ID });
    expectNoReupload();
  });

  it('다시 시작이 하루 한도면 그때 회차를 지움', async () => {
    const restart = await restartAfter(QUEUE_FULL);
    vi.mocked(startAnalysis).mockReset();
    vi.mocked(startAnalysis).mockRejectedValueOnce(DAILY_LIMIT);

    const failure = await restartAnalysis(PROPOSAL_ID, restart).catch((caught: unknown) => caught);

    expect(failure).toBe(DAILY_LIMIT);
    expect(cancelAttempt).toHaveBeenCalledWith(PROPOSAL_ID, ATTEMPT_ID);
  });
});
