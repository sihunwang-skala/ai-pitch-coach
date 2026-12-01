// src/lib/visionDetect.test.ts — 감지 결과를 timeline에 넣기 전에 다듬는 함수 확인
import { describe, expect, it } from 'vitest';
import { createTimeline } from './media';
import { mergePasses, toTimelineFrame, type TimelineFrame } from './visionDetect';

async function readJson(blob: Blob): Promise<unknown> {
  return JSON.parse(await blob.text());
}

describe('toTimelineFrame', () => {
  it('서버로 안 보내는 _landmarks·_raw만 빼고 나머지는 그대로 둠', () => {
    const frame = toTimelineFrame({ t: 0.1, face: true, yaw: 3, _landmarks: { a: 1 }, _raw: {} });
    expect(frame).toEqual({ t: 0.1, face: true, yaw: 3 });
  });
});

describe('mergePasses', () => {
  it('자세·얼굴·손 결과가 모두 있는 시각만 시간 순으로 남김', () => {
    const byTime = new Map<number, TimelineFrame>([
      [0.2, { t: 0.2, pose: true, face: true, hk: [] }],
      [0.1, { t: 0.1, pose: true, face: false, hk: ['open_palm'] }],
      [0.3, { t: 0.3, pose: true, face: true }], // 손 훑기에서 빠진 장면
    ]);
    expect(mergePasses(byTime).map((frame) => frame.t)).toEqual([0.1, 0.2]);
  });
});

describe('createTimeline', () => {
  const frames: TimelineFrame[] = [{ t: 0, pose: true, face: true, hk: [] }];
  const caption = { live_id: 'live-1', failed: 0, skipped: 0 };

  it('영상 올리기: 감지한 장면과 slide_video를 엔진 화면과 같은 칸 이름으로 넣음', async () => {
    expect(await readJson(createTimeline(frames, null, { slideVideo: true }))).toEqual({
      fps: 10,
      frames,
      slide_video: true,
    });
  });

  it('영상 올리기: 감지를 못 했어도 slide_video는 넣음', async () => {
    expect(await readJson(createTimeline(null, null, { slideVideo: true }))).toEqual({
      slide_video: true,
    });
  });

  it('실시간 발표: 받아쓰기 세션을 같이 넣고 slide_video는 안 넣음', async () => {
    expect(await readJson(createTimeline(frames, caption))).toEqual({
      fps: 10,
      frames,
      live_caption: caption,
    });
  });

  it('실시간 발표: 감지를 못 했으면 예전처럼 보냄 (빈 timeline 또는 받아쓰기만)', async () => {
    expect(await readJson(createTimeline(null))).toEqual({});
    expect(await readJson(createTimeline([], caption))).toEqual({ live_caption: caption });
  });
});
