// pages/Report/sceneTypes.ts — 리포트의 장면·체크 칸 (12/3 작업 명세 W3 C5·C9 그대로)
// ※ 임시 자리: 승민 님 W-B4 PR이 types/api.ts에 같은 모양으로 선택 필드(?:)를 더함. 그 PR이 머지되면 이 파일을 지우고 types/api.ts 것을 씀
// 예전 백엔드는 이 칸들을 안 줌(undefined) → 읽는 쪽은 undefined·null을 둘 다 '없음'으로 봄
import type { ReportItem, ReportView } from '@/types/api';

// C9 · 사전 코칭에서 고른 행동
export type CoachingPlanKind = 'PAUSE' | 'VOLUME' | 'PITCH' | 'SLOWER' | 'GESTURE';

export type Plan = { kind: CoachingPlanKind; instruction: string; anchorText: string };

export type Observation = {
  status: 'OBSERVED' | 'NOT_OBSERVED' | 'UNAVAILABLE';
  value: number | boolean | null;
  unit: string | null;
  reason: string | null;
};

// 엔진 scene_cards — 겹치지 않는 장면 최대 3장
export interface SceneCard {
  id: string;
  messageId: string | null;
  t0: number;
  t1: number;
  observation: string;
  nextAction: string;
  basis: unknown;
  evidenceLevel: '측정' | '관찰';
  confidenceBadge: string;
}

// 엔진 emphasis — 문장 하나의 전달 단서. 단서 수(cuesExpected 등)는 내부 기록이라 화면에 안 씀 (F7)
export interface EmphasisRow {
  messageId: string | null;
  messageText: string | null;
  t0: number;
  t1: number;
  cues: {
    loud: boolean | null;
    pauseAfter: boolean | null;
    pitch: boolean | null;
    gesture: boolean | null;
  };
  selectedPlan: Plan | null;
  planObservation: Observation | null;
  cuesExpected: number | null;
  cuesMeasurable: number | null;
  cuesObserved: number | null;
  observed: string;
  loudDbDelta: number | null;
  pauseAfter: number | null;
  pitchDelta: number | null;
  fillersBefore: number;
  rateRatio: number | null;
  pauseBefore: number | null;
  labels: string[];
}

// 고른 목표의 결과 — 메시지 정렬에 실패해도 남음 (시각만 null일 수 있음)
export interface CoachingOutcome {
  messageId: string;
  selectedPlan: Plan;
  planObservation: Observation;
  t0: number | null;
  t1: number | null;
}

export interface CaptureCheck {
  badge: string;
  items: Array<{
    kind: string;
    ok: boolean | null;
    value: unknown;
    message: string;
    informational: boolean;
  }>;
}

export interface ReportScenes {
  coachingOutcomes: CoachingOutcome[]; // 옛 리포트는 []
  cards: SceneCard[];
  emphasis: EmphasisRow[];
  captureCheck: CaptureCheck | null;
  resolved: Array<{ id: string; messageId: string; resolved: boolean }>;
}

// 유형별 확인 항목 (structure 항목만 채움) — 설득형 R1·R2, 청중 참여형 P1·P2
export interface StructureCheck {
  id: string;
  label: string;
  pass: boolean | null;
  quote: string;
  rejected: string;
  waitAfterSec?: number | null; // P1만: 질문 끝 → 다음 발표자 말까지 초. 바로 이어 말했으면 0, 못 쟀으면 null
  delivered: number | null;
  total: number | null;
}

// W-B4 뒤 ReportView 모양 (context·scenes·items[].checks가 더해짐)
export type ReportItemWithChecks = ReportItem & { checks?: StructureCheck[] | null };

export type ReportWithScenes = Omit<ReportView, 'items'> & {
  context?: string[];
  scenes?: ReportScenes | null;
  items: ReportItemWithChecks[];
};
