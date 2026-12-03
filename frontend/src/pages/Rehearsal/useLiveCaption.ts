// pages/Rehearsal/useLiveCaption.ts — 실시간 발표 중 음성을 조각으로 나눠 받아쓰기 서버로 보내는 훅 (백엔드 #157)
// 녹화 상태(useRecorder)를 따라감: 녹화 중에만 소리를 세고, 일시정지 동안은 버림
// 발표를 끝낼 때 finish()로 마지막 조각까지 보내고 timeline.live_caption 값을 받음
// snapshot()은 같은 소리로 잰 실시간 지표 값 (말 빠르기·목소리 크기·긴 침묵·채움말)
import { useCallback, useEffect, useRef } from 'react';
import { endLiveSession, openLiveSession, sendLiveChunk } from '@/api/live';
import { LiveCapture, type LiveAudioSnapshot } from '@/lib/liveCaption/liveCapture';
import type { LiveCaptionSummary } from '@/lib/liveCaption/liveCaptionSender';
import type { RecorderState } from './useRecorder';

const PCM_BYTES_PER_SEC = 16000 * 2; // 조각은 16kHz 모노 PCM16

export function useLiveCaption(
  proposalId: number,
  stream: MediaStream | null,
  recorderState: RecorderState,
  externalAiConsent: boolean,
): {
  finish: () => Promise<LiveCaptionSummary | null>;
  snapshot: () => LiveAudioSnapshot | null;
} {
  const requestId = useRef<string | null>(null);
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
    captureRef.current?.setRecording(
      recorderState === 'recording',
      externalAiConsent
        ? {
            open: () => openLiveSession(proposalId, (requestId.current ??= crypto.randomUUID())),
            send: async (liveId, offset, pcm) => {
              const words = await sendLiveChunk(proposalId, liveId, offset, pcm);
              captureRef.current?.addWords(
                offset,
                offset + pcm.byteLength / PCM_BYTES_PER_SEC,
                words,
              );
            },
            end: (liveId, skipped) => endLiveSession(proposalId, liveId, skipped),
          }
        : undefined,
    );
  }, [recorderState, proposalId, externalAiConsent]);

  const finish = useCallback(async () => {
    const capture = captureRef.current;
    if (capture === null) return null;
    return capture.finish();
  }, []);

  const snapshot = useCallback(() => captureRef.current?.snapshot() ?? null, []);

  return { finish, snapshot };
}
