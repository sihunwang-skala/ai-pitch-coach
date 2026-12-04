// 녹화본 만들기 — 카메라·마이크가 끊겨 녹화기가 이미 멈췄어도 모은 조각을 돌려주는지 (#414 지원 님 리뷰)
import { describe, expect, it } from 'vitest';
import { canRecord, finishRecording } from './useRecorder';

function fakeRecorder(state: RecordingState) {
  const recorder = {
    state,
    mimeType: 'video/webm',
    stopCalls: 0,
    onstop: null as ((event: Event) => void) | null,
    ondataavailable: null as ((event: BlobEvent) => void) | null,
    stop() {
      recorder.stopCalls += 1;
      recorder.state = 'inactive';
      recorder.onstop?.(new Event('stop'));
    },
  };
  return recorder;
}

describe('녹화본 만들기', () => {
  it('녹화 중이면 녹화기를 멈춘 뒤 모은 조각을 합친다', async () => {
    const recorder = fakeRecorder('recording');
    const blob = await finishRecording(recorder, [new Blob(['ab'], { type: 'video/webm' })]);
    expect(recorder.stopCalls).toBe(1);
    expect(blob.size).toBe(2);
    expect(blob.type).toBe('video/webm');
  });

  it('장치가 끊겨 녹화기가 이미 멈췄으면 멈춤 신호를 기다리지 않고 모은 조각을 돌려준다', async () => {
    const recorder = fakeRecorder('inactive');
    const blob = await finishRecording(recorder, [new Blob(['abc'], { type: 'video/webm' })]);
    expect(recorder.stopCalls).toBe(0);
    expect(blob.size).toBe(3);
  });
});

describe('녹화를 시작할 수 있는지', () => {
  const stream = (...states: MediaStreamTrackState[]) => ({
    getTracks: () => states.map((readyState) => ({ readyState }) as MediaStreamTrack),
  });

  it('모든 트랙이 살아 있으면 시작한다', () => {
    expect(canRecord(stream('live', 'live'))).toBe(true);
  });

  it('시작 전에 트랙 하나가 끊겼으면 시작하지 않는다', () => {
    expect(canRecord(stream('live', 'ended'))).toBe(false);
  });

  it('트랙이 없으면 시작하지 않는다', () => {
    expect(canRecord(stream())).toBe(false);
  });
});
