// src/queries/attempts.ts — 리허설 영상 올리기 + 분석 시작, 분석 상태 확인 훅
import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query';
import {
  cancelAttempt,
  createAttempt,
  getAttempts,
  getAttemptStatus,
  startAnalysis,
  saveRecording,
} from '@/api/attempts';
import { ApiError, FALLBACK_MESSAGE } from '@/api/client';
import { queryKeys } from '@/api/queryKeys';
import { completeVideoUpload, putVideoToS3, requestVideoUpload } from '@/api/videos';
import { queryClient } from '@/lib/queryClient';
import type { AttemptStatusResponse, VideoSource } from '@/types/api';

export interface SubmitRehearsalInput {
  externalAiConsent?: boolean;
  source: VideoSource; // 'RECORDING' = 실시간 발표로 녹화 / 'UPLOAD' = 파일 올리기
  video: Blob; // 녹화한 영상 또는 고른 파일
  fileName: string;
  contentType?: string; // 영상 종류. 안 주면 video.type을 씀 (file.type이 빈 글자로 오는 파일 때문에 둠)
  // 브라우저 감지 결과 JSON (lib/media의 createTimeline()). 영상 올리기와 감지를 같이 돌릴 때는 Promise —
  // 영상을 다 올리고 완료를 알린 뒤 분석을 시작하기 직전에 기다림. 거절되면 회차를 지우고 그 오류를 던짐
  timeline: Blob | Promise<Blob>;
  cleanupAttemptId?: number; // 이전 업로드 실패 때 취소 응답을 받지 못한 회차
  onUploadProgress?: (ratio: number) => void; // 영상이 올라간 비율(0~1)을 받을 때마다 불림
}

// 분석 시작만 다시 할 때 필요한 것 — 영상은 이미 서버로 보내서 다시 올리지 않음
export interface AnalysisRestart {
  storeOnly?: boolean;
  attemptId: number;
  videoId: number;
  timeline: Blob;
  // true면 분석 시작 전에 업로드 완료 확인부터 다시 (분석 시작이 409 VIDEO_NOT_UPLOADED였을 때)
  checkUpload: boolean;
  recording?: true; // 완료 확인에서 실제 파일이 없다고 밝혀지면 녹화본으로 재업로드
}

// 영상을 다 올린 뒤 분석 시작이 실패했는데, 같은 회차·영상으로 다시 해 보면 되는 경우 (#139·#151 지원 님)
// 화면은 이 오류면 회차를 지우지 않고 '분석 다시 시작' 버튼을 보여 줌
// 문장은 서버가 준 그대로, 응답을 못 받았으면(연결 끊김) 공통 문구 (코드 없는 5xx는 client.ts가 이미 공통 문구로 만듦)
export class AnalysisStartError extends Error {
  restart: AnalysisRestart;

  constructor(cause: unknown, restart: AnalysisRestart) {
    super(cause instanceof ApiError ? cause.message : FALLBACK_MESSAGE);
    this.name = 'AnalysisStartError';
    this.restart = restart;
  }
}

// 업로드를 다시 해야 할 때만 원본 녹화로 돌아간다. 분석 접수까지 갔으면 AnalysisStartError 경로를 쓴다.
export class RecordingUploadError extends Error {
  readonly cleanupAttemptId?: number;
  constructor(cause: unknown, cleanupAttemptId?: number) {
    super(
      cause instanceof ApiError ? cause.message : '녹화본을 올리지 못했어요. 다시 시도해 주세요.',
    );
    this.name = 'RecordingUploadError';
    this.cleanupAttemptId = cleanupAttemptId;
  }
}

async function cancelUnsubmitted(proposalId: number, attemptId: number): Promise<void> {
  try {
    await cancelAttempt(proposalId, attemptId);
  } catch (error) {
    if (!isAttemptGone(error)) throw error; // 앞선 삭제는 성공하고 응답만 사라졌을 수 있다.
  }
}

function isIncompleteUpload(error: unknown) {
  return error instanceof ApiError && error.code === 'VIDEO_UPLOAD_INCOMPLETE';
}

async function failRecordingUpload(
  proposalId: number,
  attemptId: number,
  error: unknown,
): Promise<never> {
  try {
    await cancelUnsubmitted(proposalId, attemptId);
  } catch {
    // 업로드 도중 끊긴 연결로 취소도 확인되지 않으면 다음 업로드에서 먼저 정리한다.
    throw new RecordingUploadError(error, attemptId);
  }
  throw new RecordingUploadError(error);
}

// 서버가 요청을 처리했는지 알 수 없는 실패 — 이때 회차를 지우면 연결이 잠깐 돌아온 사이 DELETE만 성공해 올린 영상을 잃음
// - 응답을 못 받음: fetch가 연결 끊김으로 reject (ApiError가 아님) (#151 지원 님 P1)
// - 우리 오류 본문이 없는 5xx: Ingress·프록시가 직접 준 502·503·504 HTML 등 → client.ts가 code null로 만듦 (#151 지원 님 P1)
function isUnknownOutcome(error: unknown): boolean {
  return !(error instanceof ApiError) || (error.code === null && error.status >= 500);
}

// 잠깐 안 닿은 것 — 같은 단계를 다시 하면 될 수 있음. 서버는 실패하면 잡아 둔 것을 풀어 둠
// 엔진이 받았는데 답만 사라졌어도 같은 회차·영상이면 같은 멱등 키라 같은 작업을 돌려줌
const TRANSIENT_CODES = new Set([
  'DOCUMENT_PROCESSING_BUSY', // 문서가 준비되면 같은 회차에서 분석을 다시 접수
  'MULTIPART_UPLOAD_BUSY', // 본문 접수 전 거절된 업로드
  'ENGINE_UNAVAILABLE', // 502
  'ENGINE_BUSY', // 503
  'ENGINE_TIMEOUT', // 504
  'STORAGE_UNAVAILABLE', // 502
  'INTERNAL_ERROR', // 500, 서버가 예상 못 한 오류 — 어디까지 처리했는지 모름
]);

function isTransient(error: unknown): boolean {
  if (isUnknownOutcome(error)) return true;
  return error instanceof ApiError && error.code !== null && TRANSIENT_CODES.has(error.code);
}

// 분석 시작 실패를 다시 해 볼 수 있는지 — 409 같은 status가 아니라 오류 코드로 봄 (#151 승민 님: 다른 409까지 잡히지 않게)
// - 위의 잠깐 안 닿은 실패 → 시작만 다시
// - 409 ANALYSIS_START_RETRY: 접수 확정이 늦음(잡아 둔 5분이 지남, 다른 요청이 넘겨받음) → 시작만 다시 (#153)
// - 429 ANALYSIS_QUEUE_FULL: 분석이 밀려 있음 → 시작만 다시
// - 409 VIDEO_NOT_UPLOADED: 서버가 업로드 완료를 아직 확인 못 함 → 업로드 완료 확인부터 다시 (#151 지원 님)
// 그 밖(하루 한도 ANALYSIS_DAILY_LIMIT, ATTEMPT_INVALID_STATUS, 코드 없는 4xx 등)은 다시 해도 안 돼서 'none'
// → 예전처럼 회차를 지움
type RestartKind = 'start' | 'checkUpload' | 'none';

function getRestartKind(error: unknown): RestartKind {
  if (isTransient(error)) return 'start';
  if (!(error instanceof ApiError)) return 'none';
  switch (error.code) {
    case 'ANALYSIS_START_RETRY':
    case 'ANALYSIS_QUEUE_FULL':
      return 'start';
    case 'VIDEO_NOT_UPLOADED':
      return 'checkUpload';
    default:
      return 'none';
  }
}

// 다시 시작할 때 화면이 꺼낼 정보. 다시 시작할 수 없는 오류면 null
export function getAnalysisRestart(error: unknown): AnalysisRestart | null {
  return error instanceof AnalysisStartError ? error.restart : null;
}

// 업로드 완료 확인. 잠깐 안 닿은 실패(isTransient)면 회차를 두고 다음에 완료 확인부터 다시
// 그 밖(영상이 저장소에 없음 VIDEO_UPLOAD_INCOMPLETE, 영상이 없음 VIDEO_NOT_FOUND 등)은 그 오류를 그대로 던짐
// → 회차를 지우고 다시 올리게. 다시 해도 안 될 실패에 버튼만 계속 남지 않게
// 두 번 불러도 같은 결과라 다시 불러도 됨 (서버가 저장소에 직접 물어봄)
async function completeOrKeep(restart: AnalysisRestart): Promise<void> {
  try {
    await completeVideoUpload(restart.videoId);
  } catch (error) {
    if (!isTransient(error)) throw error;
    throw new AnalysisStartError(error, { ...restart, checkUpload: true });
  }
}

// 분석 시작. 다시 해 볼 실패는 AnalysisStartError로 바꿔 던짐
// checkUpload면 업로드 완료 확인부터 다시 부름 (분석 시작이 VIDEO_NOT_UPLOADED였거나 완료 확인이 실패했을 때)
// 다시 시작했는데 다른 요청이 이미 시작했거나 잡고 있으면 서버가 200으로 지금 상태(ANALYZING·UPLOADING)를 줌 → 분석 중 창
// 같은 회차·영상으로 다시 시작해도 서버가 같은 멱등 키로 엔진을 불러서 같은 작업을 다시 맡기지 않음
async function startOrKeep(
  proposalId: number,
  restart: AnalysisRestart,
): Promise<AttemptStatusResponse> {
  if (restart.checkUpload) await completeOrKeep(restart);
  try {
    if (restart.storeOnly)
      return await saveRecording(proposalId, restart.attemptId, restart.videoId, restart.timeline);
    return await startAnalysis(proposalId, restart.attemptId, restart.videoId, restart.timeline);
  } catch (error) {
    const kind = getRestartKind(error);
    if (kind === 'none') throw error;
    throw new AnalysisStartError(error, { ...restart, checkUpload: kind === 'checkUpload' });
  }
}

// 영상 하나를 올리고 분석을 시작함. 순서: 회차 만들기 → 업로드 주소 받기 → S3에 올리기 → 업로드 완료 → 분석 시작
// 분석 시작만 다시 하면 되는 실패면 회차를 남기고, 그 밖에 중간에 실패하면 만든 회차를 지움 (영상 없는 빈 회차가 남지 않게)
export async function submitRehearsal(
  proposalId: number,
  input: SubmitRehearsalInput,
): Promise<AttemptStatusResponse> {
  if (input.cleanupAttemptId !== undefined) {
    try {
      await cancelUnsubmitted(proposalId, input.cleanupAttemptId);
    } catch (error) {
      throw new RecordingUploadError(error, input.cleanupAttemptId);
    }
  }
  // 1) 회차 만들기
  const attempt = await createAttempt(proposalId, input.source, !input.externalAiConsent).catch(
    (error: unknown) => {
      // 아직 서버가 발급한 회차 ID가 없더라도, 네트워크 오류 때문에 녹화본을 버리지 않는다.
      if (input.source === 'RECORDING' && isTransient(error)) throw new RecordingUploadError(error);
      throw error;
    },
  );
  let uploaded = false;
  let uploadConfirmed = false;
  try {
    // 2) 업로드 주소 받기
    const upload = await requestVideoUpload({
      attemptId: attempt.attemptId,
      fileName: input.fileName,
      contentType: input.contentType ?? input.video.type,
      sizeBytes: input.video.size,
    });
    await putVideoToS3(upload, input.video, input.onUploadProgress); // 3) 받은 주소로 영상 올리기
    uploaded = true;
    // 여기부터는 영상이 저장소에 있을 수 있음 → 완료 확인·분석 시작이 실패해도 되도록 회차를 남김
    // 4) 다 올렸다고 서버에 알리기 — 감지를 기다리지 않고 바로 (회차가 감지 내내 '올리는 중'으로 남지 않게, #320 승민 님).
    //    결과는 감지가 끝난 뒤에 봄 (실패해서 '분석 다시 시작'을 하려면 timeline이 있어야 해서)
    const completing = completeVideoUpload(upload.videoId).then(
      () => null,
      (error: unknown) => error,
    );
    const restart: AnalysisRestart = {
      ...(!input.externalAiConsent && { storeOnly: true }),
      ...(input.source === 'RECORDING' && { recording: true }),
      attemptId: attempt.attemptId,
      videoId: upload.videoId,
      timeline: input.externalAiConsent
        ? await input.timeline
        : await Promise.resolve(input.timeline).catch(
            () => new Blob(['{"frames":[]}'], { type: 'application/json' }),
          ), // 같이 돌던 시선·몸짓 감지가 끝나기를 기다림
      checkUpload: false,
    };
    const completeError = await completing;
    if (completeError !== null) {
      if (!isTransient(completeError)) throw completeError;
      throw new AnalysisStartError(completeError, { ...restart, checkUpload: true });
    }
    uploadConfirmed = true;
    // 5) 분석 시작 (await를 빼면 여기서 난 오류가 아래 catch에 안 잡힘)
    return await startOrKeep(proposalId, restart);
  } catch (error) {
    if (error instanceof AnalysisStartError) throw error;
    if (uploadConfirmed && !input.externalAiConsent) {
      throw new Error(
        '영상은 저장했지만 기기 지표를 저장하지 못했어요. 영상 올리기 화면에서 이 회차를 선택해 분석할 수 있어요.',
        { cause: error },
      );
    }
    if (
      input.source === 'RECORDING' &&
      ((!uploaded &&
        (isTransient(error) ||
          (error instanceof ApiError &&
            (error.code === 'S3_UPLOAD_FAILED' || error.code === 'VIDEO_UPLOAD_LIMIT')))) ||
        isIncompleteUpload(error))
    )
      return failRecordingUpload(proposalId, attempt.attemptId, error);
    // 지우기까지 실패해도 원래 오류를 보여 주려고 .catch로 삼킴 (분석이 이미 시작됐으면 409로 안 지워짐)
    await cancelAttempt(proposalId, attempt.attemptId).catch(() => undefined);
    throw error;
  }
}

// '분석 다시 시작' — 남겨 둔 회차·영상으로 분석 시작만 다시 부름 (회차 만들기·영상 올리기는 다시 안 함)
// 또 다시 해 볼 실패면 회차를 그대로 두고, 그 밖의 실패(하루 한도, 영상이 저장소에 없음 등)면 회차를 지움
export async function restartAnalysis(
  proposalId: number,
  restart: AnalysisRestart,
): Promise<AttemptStatusResponse> {
  try {
    return await startOrKeep(proposalId, restart);
  } catch (error) {
    if (error instanceof AnalysisStartError) throw error;
    if (restart.recording && isIncompleteUpload(error)) {
      return failRecordingUpload(proposalId, restart.attemptId, error);
    }
    if (restart.storeOnly) throw error;
    await cancelAttempt(proposalId, restart.attemptId).catch(() => undefined);
    throw error;
  }
}

// 끝나면(성공·실패 모두) 회차 비교·회차 목록·내 제안 목록을 다시 받음
function refreshAttemptLists(queryClient: QueryClient, proposalId: number) {
  queryClient.invalidateQueries({ queryKey: queryKeys.compare(proposalId) });
  queryClient.invalidateQueries({ queryKey: queryKeys.attempts(proposalId) }); // 리포트의 회차 고르기
  queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
}

export function useSubmitRehearsalMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    gcTime: 0, // 화면이 녹화본을 놓으면 mutation 캐시에도 큰 Blob을 남기지 않는다.
    mutationFn: (input: SubmitRehearsalInput) => submitRehearsal(proposalId, input),
    onSettled: () => refreshAttemptLists(queryClient, proposalId),
  });
}

export function useRestartAnalysisMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (restart: AnalysisRestart) => restartAnalysis(proposalId, restart),
    onSettled: () => refreshAttemptLists(queryClient, proposalId),
  });
}

// 회차 지우기 — 실패한 회차를 정리하고 다시 할 때 씀 (UPLOADING·FAILED인 회차만 지워짐)
export function useCancelAttemptMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (attemptId: number) => cancelAttempt(proposalId, attemptId),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.compare(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.attempts(proposalId) }); // 리포트의 회차 고르기
    },
  });
}

// 헤더 알림에서 실패한 회차를 지울 때 씀. 여러 제안의 회차가 섞여 있어서 제안 번호도 같이 받음
export function useCancelWatchedAttemptMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ proposalId, attemptId }: { proposalId: number; attemptId: number }) =>
      cancelAttempt(proposalId, attemptId),
    onSettled: (_data, _error, { proposalId }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.compare(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.attempts(proposalId) }); // 리포트의 회차 고르기
    },
  });
}

// 상태를 물었더니 회차가 없다고 함(404) → 더 물을 것이 없음. 헤더 알림도 이 기준으로 '확인할 수 없어요'를 보여 줌
export function isAttemptGone(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

// 회차의 분석 상태를 묻는 설정 (UPLOADING → ANALYZING → DONE / FAILED). 끝나거나 실패할 때까지 5초마다 다시 물음
// 분석 중 창(useAttemptStatusQuery)과 헤더 알림(useQueries)이 같은 설정을 써서, 같은 회차는 한 번만 물음
export function attemptStatusOptions(proposalId: number, attemptId: number) {
  return queryOptions({
    queryKey: queryKeys.attemptStatus(proposalId, attemptId),
    queryFn: async () => {
      const status = await getAttemptStatus(proposalId, attemptId);
      // 분석이 끝났거나 실패했으면 회차 목록·회차 비교도 다시 받음 → 리포트의 회차 고르기에서 바로 고를 수 있게 (#82 리뷰)
      // 끝난 상태는 다시 묻지 않으므로(아래 staleTime·refetchInterval) 보통 회차마다 한 번. 캐시가 지워진 뒤 다시 물으면 한 번 더
      if (status.status === 'DONE' || status.status === 'FAILED') {
        void queryClient.invalidateQueries({ queryKey: queryKeys.attempts(proposalId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.compare(proposalId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.proposalHome(proposalId) }); // 홈 숫자·할 일
      }
      return status;
    },
    // 끝났거나 실패한 상태는 다시 바뀌지 않음 → 계속 최신으로 봄. 헤더 알림에 끝난 회차가 남은 채 헤더가 다시 그려져도
    // 상태를 또 묻지 않고, 그래서 회차 목록·비교도 또 받지 않음 (#85 리뷰). 분석 중이면 0 = 기본값
    staleTime: (query) => {
      const status = query.state.data?.status;
      return status === 'DONE' || status === 'FAILED' ? Infinity : 0;
    },
    refetchInterval: (query) => {
      // 회차가 없어졌으면(404, 예: 그 사이 제안을 지움) 멈춤. 잠깐 끊긴 것(배포 중 5xx·네트워크)은 계속 물음
      // — 분석 중 창도 이 설정을 써서, 오류마다 멈추면 잠깐 끊긴 뒤 분석이 끝나도 리포트로 안 넘어감
      if (isAttemptGone(query.state.error)) return false;
      const status = query.state.data?.status;
      if (status === 'DONE' || status === 'FAILED') return false;
      return 5000;
    },
  });
}

export function useAttemptStatusQuery(proposalId: number, attemptId: number) {
  return useQuery(attemptStatusOptions(proposalId, attemptId));
}

// 회차 목록 (회차 번호순) — 리포트의 회차 고르기. 분석이 끝났는지(status)도 같이 옴
// enabled: false면 묻지 않음 (주소의 제안 번호가 잘못됐을 때)
export function useAttemptsQuery(proposalId: number, options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: queryKeys.attempts(proposalId),
    queryFn: () => getAttempts(proposalId),
    enabled: options?.enabled ?? true,
  });
}
