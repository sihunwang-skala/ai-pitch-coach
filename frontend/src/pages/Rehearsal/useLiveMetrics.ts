// pages/Rehearsal/useLiveMetrics.ts — 녹화 중 2초마다 실시간 지표 카드 값을 새로 만듦 (#15)
// 소리·장면은 useLiveCaption·useLiveVision이 이미 모아 두고, 여기는 2초마다 읽어 계산만 함 (장면마다 따로 계산하지 않음)
// 녹화 전에는 '측정 전', 일시정지·녹화 끝에는 마지막 값을 그대로 둠
import { useEffect, useRef, useState } from 'react';
import type { LiveAudioSnapshot } from '@/lib/liveCaption/liveCapture';
import { gazeFrontShare } from '@/lib/liveMetrics/gaze';
import type { TimelineFrame } from '@/lib/visionDetect';
import type { LiveMetric } from './components/LiveMetrics';
import { buildLiveMetrics, EMPTY_LIVE_METRICS } from './liveMetrics';
import type { RecorderState } from './useRecorder';

export const LIVE_METRICS_INTERVAL_MS = 2000; // 카드 안내 '지표는 2초마다 바뀌어요'

interface LiveMetricsSources {
  audio: () => LiveAudioSnapshot | null;
  frames: () => readonly TimelineFrame[];
  recordedSec: number;
}

export function useLiveMetrics(
  recorderState: RecorderState,
  { audio, frames, recordedSec }: LiveMetricsSources,
): LiveMetric[] {
  const [metrics, setMetrics] = useState<LiveMetric[]>(EMPTY_LIVE_METRICS);
  const recordedRef = useRef(recordedSec);
  useEffect(() => {
    recordedRef.current = recordedSec;
  }, [recordedSec]);

  useEffect(() => {
    if (recorderState !== 'recording') return;
    const update = () =>
      setMetrics(
        buildLiveMetrics({
          audio: audio(),
          gazeShare: gazeFrontShare(frames()),
          recordedSec: recordedRef.current,
        }),
      );
    update(); // 녹화를 시작하자마자 '재는 중'으로
    const timer = setInterval(update, LIVE_METRICS_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [recorderState, audio, frames]);

  return recorderState === 'idle' ? EMPTY_LIVE_METRICS : metrics;
}
