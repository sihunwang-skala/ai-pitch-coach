// pages/Rehearsal/useLiveCaption.ts — 실시간 발표 중 음성을 조각으로 나눠 받아쓰기 서버로 보내는 훅 (백엔드 #157)
// 녹화 상태(useRecorder)를 따라감: 녹화 중에만 소리를 세고, 일시정지 동안은 버림
// 발표를 끝낼 때 finish()로 마지막 조각까지 보내고 timeline.live_caption 값을 받음
import { useCallback, useEffect, useRef } from 'react';
import { endLiveSession, openLiveSession, sendLiveChunk } from '@/api/live';
import { LiveCapture } from '@/lib/liveCaption/liveCapture';
import type { LiveCaptionSummary } from '@/lib/liveCaption/liveCaptionSender';
import type { RecorderState } from './useRecorder';

export function useLiveCaption(
  proposalId: number,
  stream: MediaStream | null,
  recorderState: RecorderState,
): { finish: () => Promise<LiveCaptionSummary | null> } {
  const captureRef = useRef<LiveCapture | null>(null);

  // 장치가 켜지면 소리 잡기를 준비함. 화면을 떠나거나 장치가 바뀌면 멈춤
  useEffect(() => {
    if (stream === null) return;
    const capture = new LiveCapture(stream);
    captureRef.current = capture;
    return () => {
      capture.abandon();
      if (captureRef.current === capture) captureRef.current = null;
    };
  }, [stream]);

  // 녹화를 시작·멈춤·이어 할 때 따라감
  useEffect(() => {
    if (recorderState !== 'recording' && recorderState !== 'paused') return;
    captureRef.current?.setRecording(recorderState === 'recording', {
      open: () => openLiveSession(proposalId),
      send: (liveId, offset, pcm) => sendLiveChunk(proposalId, liveId, offset, pcm),
      end: (liveId, skipped) => endLiveSession(proposalId, liveId, skipped),
    });
  }, [recorderState, proposalId]);

  const finish = useCallback(async () => {
    const capture = captureRef.current;
    if (capture === null) return null;
    return capture.finish();
  }, []);

  return { finish };
}
