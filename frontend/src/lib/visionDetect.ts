// src/lib/visionDetect.ts — 브라우저에서 영상의 얼굴·자세·손을 감지해 timeline의 frames를 만듦 (MediaPipe)
// 감지 코드는 엔진과 같은 것(lib/vision/, 엔진 web/js/vision/의 복사본)을 쓰고, 여기는 그것을 부르는 순서만 둠
// 감지를 못 해도 영상 올리기·분석은 계속돼야 해서, 실패는 오류를 던지지 않고 null로 돌려줌
import { MotionDetector, type FrameHint, type VisionFrame } from '@/lib/vision/detect';

export const VISION_FPS = 10; // 0.1초마다 한 장면
// 모델·wasm 주소: 프론트 이미지의 /mediapipe/ (Dockerfile이 tools/fetch-mediapipe.sh로 받아 둠)
// 로컬 개발은 frontend/public/mediapipe/에 같은 스크립트로 받아 두어야 함 (없으면 감지 없이 올라감)
const VISION_BASE = '/mediapipe/';
// 앱 이미지에는 자세 모델이 lite만 있음 — full·heavy를 고르면 404 (엔진 PR #110)
const POSE_MODEL = 'lite';

// 서버로 보내는 장면 — 화면에 점을 그릴 때만 쓰는 값(_landmarks)과 연구용 원자료(_raw)는 뺌
export type TimelineFrame = Omit<VisionFrame, '_landmarks' | '_raw'>;

export function toTimelineFrame(frame: VisionFrame): TimelineFrame {
  const plain = { ...frame };
  delete plain._landmarks;
  delete plain._raw;
  return plain;
}

// 실시간 발표용: 모델을 한꺼번에 올린 감지기. 못 올리면 null
export async function createLiveDetector(): Promise<MotionDetector | null> {
  const detector = new MotionDetector();
  try {
    await detector.init(undefined, { base: VISION_BASE, pose: POSE_MODEL });
    return detector;
  } catch {
    detector.close();
    return null;
  }
}

// 모델을 함께 초기화할 수 없을 때만 자세 → 얼굴 → 손을 따로 훑어 순간 메모리 사용량을 줄인다.
// 자세를 먼저 훑는 까닭: 얼굴·손을 훑을 때 같은 시각의 코·어깨·손목 위치(hint)로 발표자의 얼굴·손을 고름
const PASSES = ['pose', 'face', 'hand'] as const;
type Pass = (typeof PASSES)[number];

function toHint(frame: TimelineFrame): FrameHint {
  return {
    pose: frame.pose,
    nose: frame.nose,
    ls: frame.ls,
    rs: frame.rs,
    lw: frame.lw,
    rw: frame.rw,
  };
}

// 세 검출 결과가 모두 있는 시각만 시간 순으로 남긴다.
export function mergePasses(byTime: Map<number, TimelineFrame>): TimelineFrame[] {
  return [...byTime.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([, frame]) => frame)
    .filter((frame) => 'pose' in frame && 'face' in frame && 'hk' in frame);
}

const SEEK_WAIT_MS = 2000;
const SEEK_MAX_TRIES = 6;
const RELOAD_WAIT_MS = 5000;

// 영상 위치 옮기기. 브라우저가 "옮겼다"(seeked) 신호를 안 주고 멈추는 일이 있어서 (엔진 구현기록 43)
// 2초 안에 신호가 없으면 아주 조금(1ms) 옮겨 다시 하고, 3번째부터는 영상을 다시 불러온 뒤 옮김. 6번 실패하면 false
function seekTo(video: HTMLVideoElement, t: number): Promise<boolean> {
  return new Promise((resolve) => {
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onSeeked = () => done(true);
    function done(ok: boolean) {
      clearTimeout(timer);
      video.removeEventListener('seeked', onSeeked);
      resolve(ok);
    }
    async function go() {
      tries += 1;
      if (tries > SEEK_MAX_TRIES) {
        done(false);
        return;
      }
      if (tries >= 3) {
        // 재생기가 막힌 것으로 보고 같은 영상을 다시 불러옴
        const src = video.currentSrc || video.src;
        video.removeEventListener('seeked', onSeeked);
        video.removeAttribute('src');
        video.load();
        video.src = src;
        await new Promise<void>((loaded) => {
          video.addEventListener('loadeddata', () => loaded(), { once: true });
          setTimeout(loaded, RELOAD_WAIT_MS);
        });
        video.addEventListener('seeked', onSeeked);
      }
      timer = setTimeout(go, SEEK_WAIT_MS);
      video.currentTime = t + (tries > 1 ? 0.001 * tries : 0);
    }
    video.addEventListener('seeked', onSeeked);
    go();
  });
}

// 파일을 화면에 안 보이는 <video>로 엶. 길이·화면 크기를 못 읽으면(소리만 있는 파일, 브라우저가 못 푸는 코덱) null
function openVideo(url: string): Promise<HTMLVideoElement | null> {
  return new Promise((resolve) => {
    const video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    video.preload = 'auto';
    video.onloadedmetadata = () => {
      const ok = Number.isFinite(video.duration) && video.duration > 0 && video.videoWidth > 0;
      resolve(ok ? video : null);
    };
    video.onerror = () => resolve(null);
    video.src = url;
  });
}

const MAX_SEEK_FAILS_IN_A_ROW = 3; // 연달아 이만큼 못 옮기면 이 영상은 감지를 그만둠 (장면마다 12초씩 기다리지 않게)
const MAX_FRAME_FAILURES_IN_A_ROW = 3;
const MODEL_INIT_TIMEOUT_MS = 60_000;
const FRAME_TIMEOUT_MS = 10_000;

export interface DetectFileOptions {
  onProgress?: (ratio: number) => void; // 감지한 비율 0~1
  signal?: AbortSignal; // 그만두기 (건너뛰기, 화면을 떠남)
}

type PassResult = 'complete' | 'init-failed' | 'stopped';

// 응답 없이 종료된 Worker를 계속 기다리지 않고, 건너뛰기/화면 이탈에도 응답한다.
function waitForWorker<T>(work: Promise<T>, timeoutMs: number, signal?: AbortSignal): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const stop = (error: unknown) => {
      dispose();
      reject(error);
    };
    const onAbort = () => stop(signal?.reason);
    const timer = setTimeout(() => stop(new Error('영상 모델 응답 시간 초과')), timeoutMs);
    const dispose = () => {
      clearTimeout(timer);
      signal?.removeEventListener('abort', onAbort);
    };
    work.then((result) => {
      dispose();
      resolve(result);
    }, stop);
    if (signal?.aborted) onAbort();
    else signal?.addEventListener('abort', onAbort, { once: true });
  });
}

async function detectPass(
  video: HTMLVideoElement,
  duration: number,
  byTime: Map<number, TimelineFrame>,
  only: Pass | null,
  { onProgress, signal }: DetectFileOptions,
): Promise<PassResult> {
  if (signal?.aborted) return 'stopped';
  const detector = new MotionDetector();
  try {
    try {
      await waitForWorker(
        detector.init(undefined, { base: VISION_BASE, pose: POSE_MODEL, only }),
        MODEL_INIT_TIMEOUT_MS,
        signal,
      );
    } catch {
      return signal?.aborted ? 'stopped' : 'init-failed';
    }
    let found = 0;
    let seekFails = 0;
    let frameFailures = 0;
    for (let i = 0; i / VISION_FPS < duration; i += 1) {
      if (signal?.aborted) return 'stopped';
      const t = i / VISION_FPS;
      if (i % VISION_FPS === 0) onProgress?.(t / duration);
      if (!(await seekTo(video, t))) {
        seekFails += 1;
        if (seekFails >= MAX_SEEK_FAILS_IN_A_ROW) return 'stopped';
        continue;
      }
      seekFails = 0;
      if (signal?.aborted) return 'stopped';
      const prev = byTime.get(t);
      const hint = only !== null && only !== 'pose' && prev !== undefined ? toHint(prev) : null;
      const frame = await waitForWorker(
        detector.detect(video, t, hint).catch(() => null),
        FRAME_TIMEOUT_MS,
        signal,
      );
      if (frame === null) {
        // 단발성 오류는 건너뛴다. 연속 실패하면 앞부분만 분석에 쓰이지 않게 결과를 버린다.
        // 사람이 안 보이는 프레임은 pose/face가 false인 응답이라 실패로 세지 않는다.
        frameFailures += 1;
        if (frameFailures >= MAX_FRAME_FAILURES_IN_A_ROW) return 'stopped';
        continue;
      }
      frameFailures = 0;
      byTime.set(t, { ...prev, ...toTimelineFrame(frame) });
      found += 1;
    }
    if (signal?.aborted) return 'stopped';
    return found > 0 ? 'complete' : 'stopped'; // 감지 결과가 없으면 모션 없이 업로드한다.
  } finally {
    detector.close();
  }
}

// 업로드 영상은 0.1초마다 한 번만 읽어 같은 Worker에서 자세·얼굴·손을 차례로 감지한다.
export async function detectVideoFile(
  file: Blob,
  options: DetectFileOptions = {},
): Promise<TimelineFrame[] | null> {
  if (options.signal?.aborted) return null;
  const url = URL.createObjectURL(file);
  let video: HTMLVideoElement | null = null;
  try {
    video = await openVideo(url);
    if (video === null) return null;
    const duration = video.duration;
    const byTime = new Map<number, TimelineFrame>();
    const result = await detectPass(video, duration, byTime, null, options);
    if (result === 'stopped') return null;
    if (result === 'init-failed') {
      // 모델을 함께 올릴 수 없는 기기에서는 한 번에 하나씩 올리는 방식으로 다시 시도한다.
      for (const [index, pass] of PASSES.entries()) {
        const passResult = await detectPass(video, duration, byTime, pass, {
          signal: options.signal,
          onProgress: (ratio) => options.onProgress?.((index + ratio) / PASSES.length),
        });
        if (passResult !== 'complete') return null;
      }
    }
    const frames = mergePasses(byTime);
    options.onProgress?.(1);
    return frames.length > 0 ? frames : null;
  } catch {
    // 영상/Worker를 사용할 수 없거나 감지 중 끊기면 부분 모션 없이 올린다.
    return null;
  } finally {
    if (video !== null) {
      video.removeAttribute('src');
      video.load(); // 잡고 있던 영상 풀기
    }
    URL.revokeObjectURL(url);
  }
}
