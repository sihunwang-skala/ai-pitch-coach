// src/lib/liveMetrics/gaze.ts — 녹화 중 감지한 장면(0.1초마다)으로 '시선 % 정면'을 셈
// 판정은 리포트(엔진 analysis/motion.py gaze_front)와 같은 규칙. 엔진 화면 코드(web/js/live.js AlertEngine.front)에서 옮겨 옴
// 엔진 화면 쪽 파일은 12/2에 지워서(#244·#248) 실시간 판정은 이 파일이 원본. 리포트 규칙이 바뀌면 같이 고침
//  1) 청중 방향 = 지금까지 얼굴 방향의 중앙값. 카메라가 눈높이가 아니어도 청중을 보면 정면으로 셈 (구현기록 68)
//     10초어치(장면 100개) 전이거나 중앙값이 30°를 넘으면(처음부터 대본만 봄 등) 카메라 정면 기준
//  2) 고개 숙임 = 코-어깨 높이가 평소(중앙값)보다 어깨너비 0.15배 넘게 낮으면 정면이 아님
//  얼굴이 안 보이고 숙임도 아니면 판단 못 함 → 세지 않음
// 기준값은 rubric.json motion_rules와 같은 숫자 (바뀌면 같이)
import type { TimelineFrame } from '@/lib/visionDetect';

const RULES = {
  yawDeg: 20,
  pitchDeg: 18, // 카메라 정면 기준일 때
  basePitchDeg: 15, // 청중 방향으로 보정했을 때
  baseMaxDeg: 30,
  headDropDown: 0.15,
  headDropMaxTilt: 0.3,
};
// 장면은 0.1초마다라, 엔진 화면(0.2초마다 50개 = 10초, 3000개 = 10분)과 같은 시간이 되게 개수를 두 배로
const MIN_BASE_FRAMES = 100; // 10초어치 모여야 청중 방향·평소 고개 높이를 잡음
const MAX_BASE_FRAMES = 6000; // 기준은 최근 10분 장면으로 잡음
export const GAZE_WINDOW_SEC = 30; // 최근 30초 장면으로 % 정면을 셈 [설계값: 지금 모습이 보이게 짧게, 2초마다 크게 흔들리지 않게]
const MIN_JUDGED = 10; // 판단한 장면이 1초어치 안 되면 값을 안 냄

// 고개 높이 = (어깨 중심 y − 코 y) ÷ 어깨너비. 어깨가 겹치거나(옆으로 돎) 많이 기울면 null (motion.head_drops와 같음)
export function headHeight(frame: TimelineFrame): number | null {
  const { pose, nose, ls, rs } = frame;
  if (pose !== true || nose === undefined || ls === undefined || rs === undefined) return null;
  const width = Math.abs(ls[0] - rs[0]);
  if (width < 0.02 || Math.abs(ls[1] - rs[1]) / width >= RULES.headDropMaxTilt) return null;
  return ((ls[1] + rs[1]) / 2 - nose[1]) / width;
}

function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[sorted.length >> 1] ?? null;
}

// 최근 장면 중 청중을 본 비율 0~1. 판단한 장면이 모자라면 null
export function gazeFrontShare(
  frames: readonly TimelineFrame[],
  windowSec = GAZE_WINDOW_SEC,
): number | null {
  const last = frames.at(-1);
  if (last === undefined) return null;
  const base = frames.slice(-MAX_BASE_FRAMES);

  const faces = base.filter((f) => f.face === true && f.yaw !== undefined && f.pitch !== undefined);
  let center: [number, number] | null = null;
  if (faces.length >= MIN_BASE_FRAMES) {
    const yaw = median(faces.map((f) => f.yaw ?? 0)) ?? 0;
    const pitch = median(faces.map((f) => f.pitch ?? 0)) ?? 0;
    if (Math.abs(yaw) <= RULES.baseMaxDeg && Math.abs(pitch) <= RULES.baseMaxDeg) {
      center = [yaw, pitch];
    }
  }
  const heights = base.map(headHeight).filter((h): h is number => h !== null);
  const baseHeight = heights.length >= MIN_BASE_FRAMES ? median(heights) : null;

  let front = 0;
  let judged = 0;
  for (const frame of frames) {
    if (frame.t < last.t - windowSec) continue;
    const result = isFront(frame, center, baseHeight);
    if (result === null) continue;
    judged += 1;
    if (result) front += 1;
  }
  return judged < MIN_JUDGED ? null : front / judged;
}

function isFront(
  frame: TimelineFrame,
  center: [number, number] | null,
  baseHeight: number | null,
): boolean | null {
  const height = headHeight(frame);
  if (baseHeight !== null && height !== null && height - baseHeight < -RULES.headDropDown) {
    return false;
  }
  if (frame.face !== true || frame.yaw === undefined || frame.pitch === undefined) return null;
  const [yaw, pitch] = center ?? [0, 0];
  const pitchTol = center === null ? RULES.pitchDeg : RULES.basePitchDeg;
  return Math.abs(frame.yaw - yaw) < RULES.yawDeg && Math.abs(frame.pitch - pitch) < pitchTol;
}
