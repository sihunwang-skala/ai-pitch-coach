// src/lib/videoFrames.ts — 영상의 몇 시각을 그림(JPEG data URL)으로 잘라 냄 (리포트 내보내기의 '문제 구간 장면')
// 화면에 안 보이는 영상을 하나 따로 열어서 그 시각으로 옮긴 뒤 canvas에 그림
// 영상 저장소가 다른 주소라 CORS가 허락돼야 canvas에서 꺼낼 수 있음 → 안 되면 그 장면은 null (부르는 쪽이 글로 대신함)

const SEEK_TIMEOUT_MS = 8000; // 한 장면을 기다리는 최대 시간
const FRAME_WIDTH = 480; // 잘라 낸 그림 가로(px). 16:9면 270px 높이
const JPEG_QUALITY = 0.8;

function waitFor(video: HTMLVideoElement, event: 'loadeddata' | 'seeked'): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      cleanup();
      reject(new Error('timeout'));
    }, SEEK_TIMEOUT_MS);
    const onDone = () => {
      cleanup();
      resolve();
    };
    const onError = () => {
      cleanup();
      reject(new Error('video error'));
    };
    function cleanup() {
      clearTimeout(timer);
      video.removeEventListener(event, onDone);
      video.removeEventListener('error', onError);
    }
    video.addEventListener(event, onDone);
    video.addEventListener('error', onError);
  });
}

// secs 순서대로 그림을 돌려줌. 하나라도 못 자르면 그 자리는 null. 영상을 아예 못 열면 모두 null
export async function captureFrames(url: string, secs: number[]): Promise<(string | null)[]> {
  if (secs.length === 0) return [];
  const video = document.createElement('video');
  video.crossOrigin = 'anonymous'; // 저장소가 CORS를 허락할 때만 canvas에서 그림을 꺼낼 수 있음
  video.muted = true;
  video.preload = 'auto';
  video.playsInline = true;
  video.src = url;

  try {
    await waitFor(video, 'loadeddata');
  } catch {
    video.removeAttribute('src');
    return secs.map(() => null);
  }

  const canvas = document.createElement('canvas');
  const ratio = video.videoWidth > 0 ? video.videoHeight / video.videoWidth : 9 / 16;
  canvas.width = FRAME_WIDTH;
  canvas.height = Math.round(FRAME_WIDTH * ratio);
  const context = canvas.getContext('2d');

  const frames: (string | null)[] = [];
  for (const sec of secs) {
    try {
      video.currentTime = Math.max(0, Math.min(sec, (video.duration || sec) - 0.1));
      await waitFor(video, 'seeked');
      context?.drawImage(video, 0, 0, canvas.width, canvas.height);
      frames.push(canvas.toDataURL('image/jpeg', JPEG_QUALITY)); // CORS가 막히면 여기서 SecurityError
    } catch {
      frames.push(null);
    }
  }
  video.removeAttribute('src');
  video.load(); // 내려받기를 멈춤
  return frames;
}
