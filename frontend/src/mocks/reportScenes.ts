// src/mocks/reportScenes.ts — 리포트의 장면·체크 칸 예시 (작업 명세 C5·C9, 백엔드 W-B4 전까지 개발용)
// 회차마다 다른 모양을 보여 줌
//   1회차: 옛 리포트 — scenes·context·checks 없음 → 첫 화면은 기존 요약 규칙
//   2회차: 청중 참여형 — P1 질문 뒤 쉼 0초·2.4초·못 잼, P2 판단 보류, 고른 목표 없음
//   3회차부터: 설득형 — M1에 고른 쉼 목표(장면 카드 없음, 관측됨), M3 고른 목표 정렬 실패, 엔진 장면 셋
// 메시지(M1~M5)는 mocks/attempts.ts MOCK_REPORT의 메시지 판정과 같은 번호
import type { ReportItem } from '@/types/api';
import type {
  Plan,
  ReportItemWithChecks,
  ReportScenes,
  ReportWithScenes,
  StructureCheck,
} from '@/pages/Report/sceneTypes';

const PAUSE_M1: Plan = {
  kind: 'PAUSE',
  instruction: '"6개월 안에"와 "전환하겠습니다" 사이에서 한 박자 쉬기',
  // 엔진은 대본의 이웃한 두 줄을 그대로 줌 — 끊어 읽기 표시·무대 지시가 남아 있을 수 있음
  anchorText: '6개월 안에 / 전환하겠습니다.\n[일정표 가리키기] 기존 업무는 // 멈추지 않습니다.',
};

const PAUSE_M3: Plan = {
  kind: 'PAUSE',
  instruction: '"ISMS-P 인증" 앞에서 한 박자 쉬기',
  anchorText: '보안 인증(ISMS-P) 확보',
};

const PERSUASIVE_SCENES: ReportScenes = {
  // 엔진 analysis/scenes.py가 실제로 만드는 종류·문구 (id = 종류, confidence_badge = 상·중)
  cards: [
    {
      id: 'filler_before_message',
      messageId: 'M5',
      t0: 201.8,
      t1: 207.4,
      observation: '핵심 문장 직전에 군말이 들렸어요.',
      nextAction: '군말을 쉬는 시간으로 바꾸고 문장을 시작해 보세요.',
      basis: { count: 1, times: [201.2] },
      evidenceLevel: '관찰',
      confidenceBadge: '중',
    },
    {
      id: 'FILLER',
      messageId: null,
      t0: 3.2,
      t1: 18.6,
      observation: '도입 15초 동안 “음”이 3번 나왔어요.',
      nextAction: '군말 대신 잠시 쉬어 보세요.',
      basis: { code: 'FILLER' },
      evidenceLevel: '관찰',
      confidenceBadge: '중',
    },
    {
      id: 'quiet_message',
      messageId: 'M2',
      t0: 96.0,
      t1: 101.5,
      observation: '핵심 내용에서 주변보다 음량이 작았어요.',
      nextAction: '이 문장을 한 단계 크게 말해 보세요.',
      basis: { loud_db_delta: -4.2 },
      evidenceLevel: '측정',
      confidenceBadge: '상',
    },
  ],
  emphasis: [
    {
      messageId: 'M1',
      messageText: '6개월 안에 전환',
      t0: 42.5,
      t1: 47.0,
      cues: { loud: false, pauseAfter: true, pitch: null, gesture: null },
      selectedPlan: PAUSE_M1,
      planObservation: { status: 'OBSERVED', value: 0.7, unit: '초', reason: null },
      cuesExpected: 4,
      cuesMeasurable: 2,
      cuesObserved: 1,
      observed: '"6개월 안에" 뒤에 0.7초 쉬고 이어 말했어요',
      loudDbDelta: 0.8,
      pauseAfter: 0.7,
      pitchDelta: null,
      fillersBefore: 0,
      rateRatio: 1.05,
      pauseBefore: 0.4,
      labels: ['수치 전달'],
    },
    {
      messageId: 'M5',
      messageText: '반복 문의 62%',
      t0: 201.8,
      t1: 207.4,
      cues: { loud: false, pauseAfter: false, pitch: null, gesture: null },
      selectedPlan: null,
      planObservation: null,
      cuesExpected: 4,
      cuesMeasurable: 2,
      cuesObserved: 0,
      observed: '숫자 뒤에 쉬지 않고 바로 이어 말했어요',
      loudDbDelta: -0.4,
      pauseAfter: 0.1,
      pitchDelta: null,
      fillersBefore: 1,
      rateRatio: 1.31,
      pauseBefore: 0.2,
      labels: ['수치 전달'],
    },
  ],
  coachingOutcomes: [
    {
      messageId: 'M1',
      selectedPlan: PAUSE_M1,
      planObservation: { status: 'OBSERVED', value: 0.7, unit: '초', reason: null },
      t0: 42.5,
      t1: 47.0,
    },
    {
      messageId: 'M3',
      selectedPlan: PAUSE_M3,
      planObservation: {
        status: 'UNAVAILABLE',
        value: null,
        unit: null,
        reason: '발표에서 이 메시지를 말하지 않아 쉼을 잴 수 없어요',
      },
      t0: null,
      t1: null,
    },
  ],
  captureCheck: {
    badge: '일부 보류',
    items: [
      {
        kind: 'upper_body',
        ok: false,
        value: null,
        message: '상체가 화면에 다 들어오지 않아 손짓은 재지 못했어요',
        informational: false,
      },
      { kind: 'audio', ok: true, value: null, message: '소리는 잘 들렸어요', informational: false },
    ],
  },
  resolved: [],
};

const ENGAGEMENT_SCENES: ReportScenes = {
  ...PERSUASIVE_SCENES,
  emphasis: PERSUASIVE_SCENES.emphasis.map((row) => ({
    ...row,
    selectedPlan: null,
    planObservation: null,
  })),
  coachingOutcomes: [],
  captureCheck: null,
};

const PERSUASIVE_CHECKS: StructureCheck[] = [
  {
    id: 'R1',
    label: '요청을 분명히 말함',
    pass: true,
    quote: '이번 사업을 저희에게 맡겨 주십시오',
    rejected: '',
    delivered: null,
    total: null,
  },
  {
    id: 'R2',
    label: '요청의 근거를 숫자로 댐',
    pass: false,
    quote: '',
    rejected: '근거 숫자를 요청 앞뒤에서 찾지 못했어요',
    delivered: null,
    total: null,
  },
];

const ENGAGEMENT_CHECKS: StructureCheck[] = [
  {
    id: 'P1',
    label: '청중에게 질문',
    pass: true,
    quote: '여러분 부서에서는 반복 문의가 얼마나 되나요?',
    rejected: '',
    waitAfterSec: 2.4,
    delivered: null,
    total: null,
  },
  {
    id: 'P1',
    label: '청중에게 질문',
    pass: true,
    quote: '이 숫자, 많다고 보세요?',
    rejected: '',
    waitAfterSec: 0,
    delivered: null,
    total: null,
  },
  {
    id: 'P1',
    label: '청중에게 질문',
    pass: true,
    quote: '다음 장에서 같이 볼까요?',
    rejected: '',
    waitAfterSec: null,
    delivered: null,
    total: null,
  },
  {
    id: 'P2',
    label: '청중 반응을 받아 이어 감',
    pass: null,
    quote: '',
    rejected: '',
    delivered: null,
    total: null,
  },
];

function withChecks(items: ReportItem[], checks: StructureCheck[]): ReportItemWithChecks[] {
  return items.map((item) => (item.key === 'structure' ? { ...item, checks } : item));
}

// 회차 번호에 맞는 장면·체크 칸을 리포트에 붙임
export function withMockScenes<T extends ReportWithScenes>(report: T, attemptNo: number): T {
  if (attemptNo <= 1) return report;
  if (attemptNo === 2) {
    return {
      ...report,
      context: ['engagement'],
      scenes: ENGAGEMENT_SCENES,
      items: withChecks(report.items, ENGAGEMENT_CHECKS),
    };
  }
  return {
    ...report,
    context: ['request'],
    scenes: PERSUASIVE_SCENES,
    items: withChecks(report.items, PERSUASIVE_CHECKS),
  };
}
