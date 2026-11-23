// pages/Rehearsal/analysisStage.ts — 분석 단계(stage)를 화면의 단계 줄(아이콘 동그라미 + 잇는 선)로 바꾸는 규칙
import type { AnalysisStage } from '@/types/api';

// done: 끝난 단계 / now: 지금 하는 단계 / next: 아직인 단계
export type StepState = 'done' | 'now' | 'next';

export type StepIcon = 'mic' | 'chart' | 'doc';

interface AnalysisStep {
  stage: AnalysisStage;
  icon: StepIcon; // 동그라미 안에 그릴 아이콘
  label: string; // 끝났거나 아직일 때
  nowLabel: string; // 지금 하는 중일 때
}

// 화면에 보여 줄 단계 세 개 (QUEUED는 단계가 아니라 '기다리는 중' 안내로 따로 보여 줌)
export const ANALYSIS_STEPS: AnalysisStep[] = [
  { stage: 'TRANSCRIBING', icon: 'mic', label: '받아쓰기', nowLabel: '받아쓰는 중' },
  { stage: 'MEASURING', icon: 'chart', label: '지표 확인', nowLabel: '지표 확인하는 중' },
  { stage: 'REPORTING', icon: 'doc', label: '리포트 만들기', nowLabel: '리포트 만드는 중' },
];

// 서버가 준 값이 우리가 아는 단계인지 확인. 모르는 값(엔진이 새로 더한 단계)이나 값이 없으면 null → 화면은 막대 하나만 보여 줌
export function toKnownStage(value: string | null | undefined): AnalysisStage | null {
  if (value === 'QUEUED') return value;
  return ANALYSIS_STEPS.find((step) => step.stage === value)?.stage ?? null;
}

// 목록의 stepIndex번째 단계가 지금 끝났는지·하는 중인지·아직인지
export function getStepState(stepIndex: number, stage: AnalysisStage): StepState {
  // 지금 단계가 목록에서 몇 번째인지. QUEUED면 목록에 없어서 -1
  const nowIndex = ANALYSIS_STEPS.findIndex((step) => step.stage === stage);
  if (stepIndex < nowIndex) return 'done'; // 이미 지나간 단계
  return stepIndex === nowIndex ? 'now' : 'next';
}

// stepIndex번째 동그라미에서 다음 동그라미로 가는 선이 얼마나 찼는지 (0~100)
// fakePercent는 지금 단계 안에서 시간으로 어림한 값(getStagePercent, 0~90) — 지금 단계에서 나가는 선이 천천히 차오르는 데 씀
export function getLinePercent(
  stepIndex: number,
  stage: AnalysisStage,
  fakePercent: number,
): number {
  const state = getStepState(stepIndex, stage);
  if (state === 'now') return fakePercent; // 지금 단계: 다음 동그라미를 향해 천천히 참
  if (state === 'done') return 100; // 끝난 단계: 지나온 선은 다 참
  return 0;
}

const MAX_STAGE_PERCENT = 90; // 단계가 진짜로 끝나기 전에는 선이 여기까지만 참

// 지금 단계에 들어온 뒤 걸린 시간으로 어림한, 다음 동그라미로 가는 선의 길이 (0~90)
// 처음에는 빨리, 갈수록 천천히 차서 단계가 오래 걸려도 멈춰 보이지 않음. 끝까지 차는 것은 단계가 진짜 끝났을 때
// expectedStageSec: 이 단계에 걸릴 것으로 어림한 시간(초)
export function getStagePercent(elapsedSec: number, expectedStageSec: number): number {
  return Math.round(MAX_STAGE_PERCENT * (1 - Math.exp((-2 * elapsedSec) / expectedStageSec)));
}
