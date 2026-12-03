import { describe, expect, it } from 'vitest';
import type { TimelineFrame } from '@/lib/visionDetect';
import { gazeFrontShare, headHeight } from './gaze';

// 0.1초마다 장면. 어깨는 y 0.6, 너비 0.3 → 코 y 0.3이면 고개 높이 1
function frame(t: number, yaw: number, pitch: number, noseY = 0.3): TimelineFrame {
  return {
    t,
    face: true,
    yaw,
    pitch,
    pose: true,
    nose: [0.5, noseY],
    ls: [0.65, 0.6],
    rs: [0.35, 0.6],
  };
}

const frames = (from: number, count: number, make: (t: number) => TimelineFrame) =>
  Array.from({ length: count }, (_, i) => make(Math.round((from + i * 0.1) * 10) / 10));

describe('headHeight', () => {
  it('(어깨 중심 y − 코 y) ÷ 어깨너비, 어깨가 많이 기울면 null', () => {
    expect(headHeight(frame(0, 0, 0))).toBeCloseTo(1);
    expect(headHeight({ ...frame(0, 0, 0), ls: [0.65, 0.7] })).toBeNull();
  });
});

describe('gazeFrontShare', () => {
  it('장면이 없거나 판단한 장면이 1초어치 안 되면 null', () => {
    expect(gazeFrontShare([])).toBeNull();
    expect(gazeFrontShare(frames(0, 5, (t) => frame(t, 0, 0)))).toBeNull();
  });

  it('카메라 정면을 보면 1, 옆(30°)을 보면 0 — 장면 50개 전에는 카메라 정면 기준', () => {
    expect(gazeFrontShare(frames(0, 20, (t) => frame(t, 0, 0)))).toBe(1);
    expect(gazeFrontShare(frames(0, 20, (t) => frame(t, 30, 0)))).toBe(0);
  });

  it('카메라가 눈높이가 아니어도(늘 위아래 22°) 주로 본 방향을 청중으로 봄', () => {
    const list = frames(0, 100, (t) => frame(t, 0, 22));
    expect(gazeFrontShare(list)).toBe(1);
  });

  it('최근 30초 장면만 셈', () => {
    const list = [
      ...frames(0, 300, (t) => frame(t, 40, 0)), // 처음 30초는 옆을 봄
      ...frames(30, 300, (t) => frame(t, 0, 0)),
    ];
    // 청중 방향은 중앙값 → 앞을 본 장면이 절반 넘으니 0°, 최근 30초는 모두 앞
    expect(gazeFrontShare([...list, frame(60.1, 0, 0)])).toBeGreaterThan(0.95);
  });

  it('얼굴이 안 보인 장면은 세지 않고, 고개를 숙인 장면은 정면이 아님', () => {
    const list = [
      ...frames(0, 60, (t) => frame(t, 0, 0)),
      ...frames(6, 20, (t) => ({ ...frame(t, 0, 0), face: false })),
      ...frames(8, 20, (t) => frame(t, 0, 0, 0.45)), // 코가 어깨너비 0.5배 내려옴
    ];
    expect(gazeFrontShare(list)).toBeCloseTo(60 / 80);
  });
});
