// src/lib/visionDetect.ts — 브라우저에서 영상의 얼굴·자세·손을 감지해 timeline의 frames를 만듦 (MediaPipe)
// 감지 코드는 엔진과 같은 것(lib/vision/, 엔진 web/js/vision/의 복사본)을 쓰고, 여기는 그것을 부르는 순서만 둠
// 엔진 화면(ai/analysis-engine/web/js/rehearse.js)의 analyzeFile("영상 파일 빠른 분석")과 같은 방식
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

// 영상 파일은 모델마다 따로 훑음: 자세 → 얼굴 → 손. 한 번에 모델 하나만 메모리에 둠 (엔진 화면과 같음)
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

// 세 모델의 결과가 모두 있는 시각만 시간 순으로 남김 (한 모델이라도 빠진 장면은 엔진 화면도 버림)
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

export interface DetectFileOptions {
  onProgress?: (ratio: number) => void; // 감지한 비율 0~1
  signal?: AbortSignal; // 그만두기 (건너뛰기, 화면을 떠남)
}

// 영상 파일을 재생하지 않고 0.1초씩 위치만 옮기며 감지함. 못 했거나 그만뒀으면 null → 감지 없이 올림
export async function detectVideoFile(
  file: Blob,
  { onProgress, signal }: DetectFileOptions = {},
): Promise<TimelineFrame[] | null> {
  const url = URL.createObjectURL(file);
  let detector: MotionDetector | null = null;
  let video: HTMLVideoElement | null = null;
  try {
    video = await openVideo(url);
    if (video === null) return null;
    const duration = video.duration;
    const byTime = new Map<number, TimelineFrame>();

    for (let k = 0; k < PASSES.length; k += 1) {
      const pass: Pass = PASSES[k];
      if (signal?.aborted) return null;
      detector = new MotionDetector();
      await detector.init(undefined, { base: VISION_BASE, pose: POSE_MODEL, only: pass });
      let found = 0;
      let seekFails = 0;
      for (let i = 0; i / VISION_FPS < duration; i += 1) {
        if (signal?.aborted) return null;
        const t = Math.round(i * 10) / 100; // 0, 0.1, 0.2 … (소수 오차 없이)
        if (i % VISION_FPS === 0) onProgress?.((k + t / duration) / PASSES.length);
        if (!(await seekTo(video, t))) {
          seekFails += 1;
          if (seekFails >= MAX_SEEK_FAILS_IN_A_ROW) return null;
          continue;
        }
        seekFails = 0;
        const prev = byTime.get(t);
        const hint = pass !== 'pose' && prev !== undefined ? toHint(prev) : null;
        // 한 장면이 실패해도 다음 장면은 계속 (Worker가 죽었으면 모든 장면이 실패 → 아래 found 0으로 끝남)
        const frame = await detector.detect(video, t, hint).catch(() => null);
        if (frame === null) continue;
        byTime.set(t, { ...prev, ...toTimelineFrame(frame) });
        found += 1;
      }
      detector.close();
      detector = null;
      if (found === 0) return null; // 이 모델로 한 장면도 못 읽음 → 나머지 모델을 돌려도 남는 장면이 없음
    }

    const frames = mergePasses(byTime);
    onProgress?.(1);
    return frames.length > 0 ? frames : null;
  } catch {
    return null; // 모델을 못 받음(404 등), 브라우저가 Worker·WebAssembly를 못 씀 등
  } finally {
    detector?.close();
    if (video !== null) {
      video.removeAttribute('src');
      video.load(); // 잡고 있던 영상 풀기
    }
    URL.revokeObjectURL(url);
  }
}
