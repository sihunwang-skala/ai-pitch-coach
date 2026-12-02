import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { detectVideoFile } from './visionDetect';

const mocks = vi.hoisted(() => ({
  init: vi.fn(),
  detect: vi.fn(),
  close: vi.fn(),
}));

vi.mock('@/lib/vision/detect', () => ({
  MotionDetector: class {
    private only: string | null = null;

    async init(_: unknown, { only }: { only: string | null }) {
      this.only = only;
      await mocks.init(only);
    }

    detect(_: unknown, time: number, hint: unknown) {
      return mocks.detect(this.only, time, hint);
    }

    close() {
      mocks.close(this.only);
    }
  },
}));

class VideoStub extends EventTarget {
  duration = 0.2;
  videoWidth = 1620;
  onloadedmetadata: (() => void) | null = null;
  removeAttribute = vi.fn();
  load = vi.fn();

  set src(_: string) {
    queueMicrotask(() => this.onloadedmetadata?.());
  }

  set currentTime(_: number) {
    queueMicrotask(() => this.dispatchEvent(new Event('seeked')));
  }
}

describe('detectVideoFile', () => {
  let video: VideoStub;
  const file = new Blob(['video'], { type: 'video/quicktime' });
  const pose = { pose: true, ls: [0.4, 0.5], rs: [0.6, 0.5] };
  const face = { face: true, yaw: 12 };
  const hand = { hk: ['open_palm'] };
  const timeline = [0, 0.1].map((t) => ({ t, ...pose, ...face, ...hand }));

  beforeEach(() => {
    vi.resetAllMocks();
    video = new VideoStub();
    vi.stubGlobal('document', { createElement: () => video });
    mocks.init.mockResolvedValue(undefined);
    mocks.detect.mockImplementation((only: string | null, t: number) =>
      Promise.resolve({
        t,
        ...(only === null || only === 'pose' ? pose : {}),
        ...(only === null || only === 'face' ? face : {}),
        ...(only === null || only === 'hand' ? hand : {}),
        _landmarks: {},
      }),
    );
  });

  afterEach(() => vi.unstubAllGlobals());

  it('감지기 하나로 장면당 한 번씩 읽고 세 모델의 결과를 보낸다', async () => {
    const onProgress = vi.fn();
    await expect(detectVideoFile(file, { onProgress })).resolves.toEqual(timeline);
    expect(mocks.init.mock.calls).toEqual([[null]]);
    expect(mocks.detect.mock.calls).toEqual([
      [null, 0, null],
      [null, 0.1, null],
    ]);
    expect(mocks.close.mock.calls).toEqual([[null]]);
    expect(onProgress.mock.lastCall).toEqual([1]);
    expect(video.removeAttribute).toHaveBeenCalledWith('src');
    expect(video.load).toHaveBeenCalledOnce();
  });

  it('모델을 함께 초기화할 수 없으면 자세·얼굴·손을 따로 실행해 같은 결과를 보낸다', async () => {
    mocks.init.mockRejectedValueOnce(new Error('combined initialization failed'));
    await expect(detectVideoFile(file)).resolves.toEqual(timeline);
    expect(mocks.init.mock.calls).toEqual([[null], ['pose'], ['face'], ['hand']]);
    expect(mocks.close.mock.calls).toEqual([[null], ['pose'], ['face'], ['hand']]);
    expect(mocks.detect).toHaveBeenCalledWith('face', 0, expect.objectContaining(pose));
    expect(mocks.detect).toHaveBeenCalledWith('hand', 0.1, expect.objectContaining(pose));
  });

  it('사용자가 감지를 중지하면 기존 방식으로 재시도하지 않는다', async () => {
    const controller = new AbortController();
    mocks.detect.mockImplementationOnce(async () => {
      controller.abort('skip');
      return null;
    });
    await expect(detectVideoFile(file, { signal: controller.signal })).resolves.toBeNull();
    expect(mocks.init.mock.calls).toEqual([[null]]);
    expect(mocks.detect).toHaveBeenCalledOnce();
    expect(mocks.close).toHaveBeenCalledOnce();
    expect(video.load).toHaveBeenCalledOnce();
  });
});
