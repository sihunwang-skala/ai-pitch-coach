// pages/Rehearsal/useLiveVision.ts — 실시간 발표 중 카메라 화면에서 얼굴·자세·손을 감지해 모으는 훅 (MediaPipe)
// 녹화 상태(useRecorder)를 따라감: 녹화 중에만 0.1초마다 감지하고, 일시정지 동안은 쉼
// 발표를 끝낼 때 finish()로 모은 장면을 받아 timeline.frames에 넣음. 녹화 중에는 frames()로 지금까지 장면을 읽음(실시간 지표)
// 모델을 못 올렸거나 감지가 실패하면 장면이 비고, 녹화·올리기는 그대로 됨
import { useCallback, useEffect, useRef, type RefObject } from 'react';
import type { MotionDetector } from '@/lib/vision/detect';
import {
  createLiveDetector,
  toTimelineFrame,
  VISION_FPS,
  type TimelineFrame,
} from '@/lib/visionDetect';
import type { RecorderState } from './useRecorder';

export function useLiveVision(
  videoRef: RefObject<HTMLVideoElement | null>,
  recorderState: RecorderState,
): { finish: () => TimelineFrame[]; frames: () => readonly TimelineFrame[] } {
  const detectorRef = useRef<MotionDetector | null>(null);
  const framesRef = useRef<TimelineFrame[]>([]);
  const recordedMsRef = useRef(0); // 지난 녹화 구간들의 길이 합 (일시정지 전까지)

  // 화면에 들어오면 모델을 미리 올려 둠 (몇 초 걸려서, 녹화를 시작할 때 준비돼 있게). 화면을 떠나면 내림
  useEffect(() => {
    let isGone = false;
    createLiveDetector().then((detector) => {
      if (isGone) detector?.close();
      else detectorRef.current = detector;
    });
    return () => {
      isGone = true;
      detectorRef.current?.close();
      detectorRef.current = null;
    };
  }, []);

  // 녹화 중에만 0.1초마다 한 장면씩 감지
  // 장면의 시각 t는 녹화 시작 기준 초 — 녹화 파일은 일시정지한 시간을 건너뛰므로 여기서도 녹화한 시간만 셈
  useEffect(() => {
    if (recorderState !== 'recording') return;
    const resumedAt = performance.now();
    const base = recordedMsRef.current;
    const timer = setInterval(async () => {
      const video = videoRef.current;
      const detector = detectorRef.current;
      if (video === null || detector === null || video.readyState < 2) return;
      const t = (base + performance.now() - resumedAt) / 1000;
      // 앞 장면을 아직 처리 중이면 null을 줌 (느린 기기에서는 장면 수가 줄 뿐 밀리지 않음)
      const frame = await detector.detect(video, t).catch(() => null);
      if (frame !== null) framesRef.current.push(toTimelineFrame(frame));
    }, 1000 / VISION_FPS);
    return () => {
      clearInterval(timer);
      recordedMsRef.current = base + performance.now() - resumedAt;
    };
  }, [recorderState, videoRef]);

  const finish = useCallback(() => framesRef.current, []);
  const frames = useCallback((): readonly TimelineFrame[] => framesRef.current, []);

  return { finish, frames };
}
