// pages/Rehearsal/analysisStage.ts — 분석 단계(stage)를 화면의 단계 줄(아이콘 동그라미 + 잇는 선)로 바꾸는 규칙
import type { AnalysisStage, AttemptFailReason } from '@/types/api';

// done: 끝난 단계 / now: 지금 하는 단계 / next: 아직인 단계 / failed: 분석이 멈춘 단계 (분석 실패 창)
export type StepState = 'done' | 'now' | 'next' | 'failed';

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

// 영상 자체를 못 쓴 실패 — 받아쓰기를 시작하지도 못하고 멈춤
const VIDEO_FAIL_REASONS: ReadonlySet<AttemptFailReason> = new Set([
  'UPLOAD_INCOMPLETE',
  'VIDEO_URL_EXPIRED',
  'VIDEO_TOO_LONG',
  'VIDEO_UNREADABLE',
]);

// 분석이 어느 단계에서 멈췄는지 (분석 실패 창의 단계 줄). 모르면 null → 단계 줄을 숨김
// 실패하면 서버가 stage를 null로 줘서, 창이 분석 중에 마지막으로 본 단계(lastStage)로 정함
// lastStage: 분석 중에 본 마지막 단계. 창이 처음부터 실패 상태로 열렸으면 null
export function getFailedStage(
  lastStage: AnalysisStage | null,
  reason: AttemptFailReason | null,
): AnalysisStage | null {
  if (lastStage !== null && lastStage !== 'QUEUED') return lastStage;
  // 기다리다 실패했거나 본 단계가 없어도, 영상 문제면 첫 단계(받아쓰기)에서 멈춘 것
  if (reason !== null && VIDEO_FAIL_REASONS.has(reason)) return ANALYSIS_STEPS[0].stage;
  return null; // 엔진 분석 중 실패인데 어느 단계였는지 모름
}

// 분석 실패 창에서 stepIndex번째 단계의 모양 — 멈춘 단계 앞은 끝남, 멈춘 단계는 빨강, 뒤는 아직
export function getFailedStepState(stepIndex: number, failedStage: AnalysisStage): StepState {
  const failedIndex = ANALYSIS_STEPS.findIndex((step) => step.stage === failedStage);
  if (stepIndex < failedIndex) return 'done';
  return stepIndex === failedIndex ? 'failed' : 'next';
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
