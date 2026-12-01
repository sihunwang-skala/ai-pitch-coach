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
} from '@/api/attempts';
import { ApiError } from '@/api/client';
import { queryKeys } from '@/api/queryKeys';
import { completeVideoUpload, putVideoToS3, requestVideoUpload } from '@/api/videos';
import { queryClient } from '@/lib/queryClient';
import type { AttemptStatusResponse, VideoSource } from '@/types/api';

export interface SubmitRehearsalInput {
  source: VideoSource; // 'RECORDING' = 실시간 발표로 녹화 / 'UPLOAD' = 파일 올리기
  video: Blob; // 녹화한 영상 또는 고른 파일
  fileName: string;
  contentType?: string; // 영상 종류. 안 주면 video.type을 씀 (file.type이 빈 글자로 오는 파일 때문에 둠)
  timeline: Blob; // 브라우저 감지 결과 JSON (없으면 lib/media의 createEmptyTimeline())
  onUploadProgress?: (ratio: number) => void; // 영상이 올라간 비율(0~1)을 받을 때마다 불림
}

// 분석 시작만 다시 할 때 필요한 것 — 영상은 이미 서버에 올라가 있어서 다시 올리지 않음
export interface AnalysisRestart {
  attemptId: number;
  videoId: number;
  timeline: Blob;
}

// 영상을 다 올린 뒤 분석 시작이 실패했는데, 같은 회차·영상으로 분석 시작만 다시 하면 되는 경우 (#139 지원 님)
// 화면은 이 오류면 회차를 지우지 않고 '분석 다시 시작' 버튼을 보여 줌. 문장은 서버가 준 그대로
export class AnalysisStartError extends Error {
  restart: AnalysisRestart;

  constructor(cause: ApiError, restart: AnalysisRestart) {
    super(cause.message);
    this.name = 'AnalysisStartError';
    this.restart = restart;
  }
}

// 다시 시작하면 될 수 있는 실패
// - 409: 회차를 잡아 둔 시간(5분)이 지나 서버가 늦은 성공을 막았거나, 다른 요청이 먼저 시작함
// - 429 ANALYSIS_QUEUE_FULL: 분석이 밀려 있음 (잠시 뒤 다시)
// 하루 한도(ANALYSIS_DAILY_LIMIT)는 오늘 다시 해도 안 돼서 뺌 → 예전처럼 회차를 지움
function canRestart(error: unknown): error is ApiError {
  return (
    error instanceof ApiError && (error.status === 409 || error.code === 'ANALYSIS_QUEUE_FULL')
  );
}

// 다시 시작할 때 화면이 꺼낼 정보. 다시 시작할 수 없는 오류면 null
export function getAnalysisRestart(error: unknown): AnalysisRestart | null {
  return error instanceof AnalysisStartError ? error.restart : null;
}

// 분석 시작. 다시 시작하면 될 실패는 AnalysisStartError로 바꿔 던짐
// 409면 상태를 먼저 봄: 다른 요청이 이미 시작했으면(UPLOADING이 아님) 그 상태를 그대로 써서 분석 중 창으로
// 같은 회차·영상으로 다시 시작해도 서버가 같은 멱등 키로 엔진을 불러서 같은 작업을 다시 맡기지 않음
async function startOrKeep(
  proposalId: number,
  restart: AnalysisRestart,
): Promise<AttemptStatusResponse> {
  try {
    return await startAnalysis(proposalId, restart.attemptId, restart.videoId, restart.timeline);
  } catch (error) {
    if (!canRestart(error)) throw error;
    if (error.status === 409) {
      const status = await getAttemptStatus(proposalId, restart.attemptId).catch(() => null);
      if (status !== null && status.status !== 'UPLOADING') return status;
    }
    throw new AnalysisStartError(error, restart);
  }
}

// 끝나면(성공·실패 모두) 회차 비교·회차 목록·내 제안 목록을 다시 받음
function refreshAttemptLists(queryClient: QueryClient, proposalId: number) {
  queryClient.invalidateQueries({ queryKey: queryKeys.compare(proposalId) });
  queryClient.invalidateQueries({ queryKey: queryKeys.attempts(proposalId) }); // 리포트의 회차 고르기
  queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
}

// 영상 하나를 올리고 분석을 시작함. 순서: 회차 만들기 → 업로드 주소 받기 → S3에 올리기 → 업로드 완료 → 분석 시작
export function useSubmitRehearsalMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: SubmitRehearsalInput): Promise<AttemptStatusResponse> => {
      // 1) 회차 만들기
      const attempt = await createAttempt(proposalId, input.source);
      try {
        // 2) 업로드 주소 받기
        const upload = await requestVideoUpload({
          attemptId: attempt.attemptId,
          fileName: input.fileName,
          contentType: input.contentType ?? input.video.type,
          sizeBytes: input.video.size,
        });
        await putVideoToS3(upload, input.video, input.onUploadProgress); // 3) 받은 주소로 영상 올리기
        await completeVideoUpload(upload.videoId); // 4) 다 올렸다고 서버에 알리기
        // 5) 분석 시작 (await를 빼면 여기서 난 오류가 아래 catch에 안 잡힘)
        return await startOrKeep(proposalId, {
          attemptId: attempt.attemptId,
          videoId: upload.videoId,
          timeline: input.timeline,
        });
      } catch (error) {
        // 분석 시작만 다시 하면 되는 실패면 회차를 남겨 둠 — 영상이 이미 서버에 있음
        if (error instanceof AnalysisStartError) throw error;
        // 그 밖에 중간에 실패하면 만든 회차를 지움 — 안 지우면 영상 없는 빈 회차가 남음
        // 지우기까지 실패해도 원래 오류를 보여 주려고 .catch로 삼킴 (분석이 이미 시작됐으면 409로 안 지워짐)
        await cancelAttempt(proposalId, attempt.attemptId).catch(() => undefined);
        throw error;
      }
    },
    onSettled: () => refreshAttemptLists(queryClient, proposalId),
  });
}

// '분석 다시 시작' — 남겨 둔 회차·영상으로 분석 시작만 다시 부름 (회차 만들기·영상 올리기는 다시 안 함)
// 또 다시 시작하면 될 실패면 회차를 그대로 두고, 그 밖의 실패(하루 한도 등)면 useSubmitRehearsalMutation처럼 회차를 지움
export function useRestartAnalysisMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (restart: AnalysisRestart): Promise<AttemptStatusResponse> => {
      try {
        return await startOrKeep(proposalId, restart);
      } catch (error) {
        if (error instanceof AnalysisStartError) throw error;
        await cancelAttempt(proposalId, restart.attemptId).catch(() => undefined);
        throw error;
      }
    },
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
