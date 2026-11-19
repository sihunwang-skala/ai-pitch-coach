// src/queries/attempts.ts — 리허설 영상 올리기 + 분석 시작, 분석 상태 확인 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { createAttempt, getAttemptStatus, startAnalysis } from '@/api/attempts';
import { queryKeys } from '@/api/queryKeys';
import { completeVideoUpload, putVideoToS3, requestVideoUpload } from '@/api/videos';
import type { AttemptStatusResponse, VideoSource } from '@/types/api';

export interface SubmitRehearsalInput {
  source: VideoSource; // 'RECORDING' = 실시간 발표로 녹화 / 'UPLOAD' = 파일 올리기
  video: Blob; // 녹화한 영상 또는 고른 파일
  fileName: string;
  timeline: Blob; // 브라우저 감지 결과 JSON (없으면 lib/media의 createEmptyTimeline())
}

// 영상 하나를 올리고 분석을 시작함. 순서: 회차 만들기 → 업로드 주소 받기 → S3에 올리기 → 업로드 완료 → 분석 시작
// 끝나면 회차 비교(회차 목록)와 내 제안 목록을 다시 받음
export function useSubmitRehearsalMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: SubmitRehearsalInput): Promise<AttemptStatusResponse> => {
      // 1) 회차 만들기
      const attempt = await createAttempt(proposalId, input.source);
      // TODO: 아래 단계 중간에 실패하면 만든 회차 지우기 (cancelAttempt) — 안 지우면 빈 회차가 남음
      // 2) 업로드 주소 받기
      const upload = await requestVideoUpload({
        attemptId: attempt.attemptId,
        fileName: input.fileName,
        contentType: input.video.type,
        sizeBytes: input.video.size,
      });
      await putVideoToS3(upload, input.video); // 3) 받은 주소로 영상 올리기
      await completeVideoUpload(upload.videoId); // 4) 다 올렸다고 서버에 알리기
      // 5) 분석 시작
      return startAnalysis(proposalId, attempt.attemptId, upload.videoId, input.timeline);
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.compare(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
    },
  });
}

// 회차의 분석 상태 (UPLOADING → ANALYZING → DONE / FAILED)
export function useAttemptStatusQuery(proposalId: number, attemptId: number) {
  return useQuery({
    queryKey: queryKeys.attemptStatus(proposalId, attemptId),
    queryFn: () => getAttemptStatus(proposalId, attemptId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === 'DONE' || status === 'FAILED') return false;
      return 5000;
    },
  });
}
