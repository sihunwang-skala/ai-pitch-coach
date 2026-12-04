// 리포트 첫 화면 코칭 카드(최대 3장)와 상세의 규칙 (W-F2, 작업 명세 F3·C5·C9)
import { describe, expect, it } from 'vitest';
import { MOCK_REPORT } from '@/mocks/attempts';
import type { ReportAlert } from '@/types/api';
import {
  checkRows,
  checkSummary,
  coachingCards,
  contextLabel,
  messageRows,
  observationText,
  strategyScene,
} from './coachingRules';
import type {
  CoachingOutcome,
  EmphasisRow,
  Observation,
  Plan,
  ReportScenes,
  ReportWithScenes,
  SceneCard,
  StructureCheck,
} from './sceneTypes';

const PAUSE: Plan = {
  kind: 'PAUSE',
  instruction: '"95% 이상"과 "미달 항목은" 사이에서 한 박자 쉬기',
  anchorText: '95% 이상입니다',
};

function card(id: string, messageId: string | null, t0: number): SceneCard {
  return {
    id,
    messageId,
    t0,
    t1: t0 + 5,
    observation: `${id} 장면에서 말이 빨라졌어요`,
    nextAction: `${id} 다음에는 숫자 앞에서 쉬세요`,
    basis: null,
    evidenceLevel: '측정',
    confidenceBadge: '높음',
  };
}

function emphasis(
  messageId: string | null,
  t0: number,
  extra: Partial<EmphasisRow> = {},
): EmphasisRow {
  return {
    messageId,
    messageText: messageId === null ? null : `${messageId} 메시지 글`,
    t0,
    t1: t0 + 5,
    cues: { loud: false, pauseAfter: true, pitch: null, gesture: null },
    selectedPlan: null,
    planObservation: null,
    cuesExpected: 4,
    cuesMeasurable: 2,
    cuesObserved: 1,
    observed: '문장 뒤에 쉬었어요',
    loudDbDelta: 1.2,
    pauseAfter: 0.6,
    pitchDelta: null,
    fillersBefore: 0,
    rateRatio: 1.1,
    pauseBefore: 0.4,
    labels: [],
    ...extra,
  };
}

const OBSERVED: Observation = { status: 'OBSERVED', value: 0.7, unit: '초', reason: null };

function scenes(partial: Partial<ReportScenes>): ReportScenes {
  return {
    coachingOutcomes: [],
    cards: [],
    emphasis: [],
    captureCheck: null,
    resolved: [],
    ...partial,
  };
}

function report(partial: Partial<ReportWithScenes>): ReportWithScenes {
  return { ...MOCK_REPORT, ...partial };
}

const IMPROVE: ReportAlert = {
  code: 'FAST_SPEECH',
  type: 'improve',
  item: 'speech_rate',
  slide: 2,
  startSec: 30,
  endSec: 40,
  text: null,
  tip: null,
};

describe('coachingCards — 첫 화면 최대 3장', () => {
  it('다른 문장의 장면에는 음량을 붙이지 않고 선택 행 시각으로 이동한다', () => {
    const plan: Plan = { kind: 'VOLUME', instruction: '조금 크게', anchorText: '두 번째 문장' };
    const data = report({
      scenes: scenes({
        cards: [card('quiet_message', 'M1', 2)],
        emphasis: [
          emphasis('M1', 2),
          emphasis('M1', 10, {
            selectedPlan: plan,
            observed: '선택 문장의 음량',
            planObservation: { ...OBSERVED, value: 3.5, unit: 'dB' },
          }),
        ],
      }),
    });
    expect(coachingCards(data).cards.map((c) => [c.t0, c.plan?.kind])).toEqual([
      [2, undefined],
      [10, 'VOLUME'],
    ]);
    expect(messageRows(data).find((m) => m.messageId === 'M1')).toMatchObject({
      t0: 10,
      observed: '선택 문장의 음량',
    });
  });

  it('엔진 장면이 있으면 그 장면을 무엇·언제·다음 행동으로, 3장까지만', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [
            card('a', 'M2', 10),
            card('b', null, 50),
            card('c', 'M4', 90),
            card('d', 'M5', 120),
          ],
        }),
      }),
    );
    expect(result.cards).toHaveLength(3);
    expect(result.cards.map((item) => item.key)).toEqual([
      'scene-a-10',
      'scene-b-50',
      'scene-c-90',
    ]);
    expect(result.cards[0]).toMatchObject({
      source: 'scene',
      messageId: 'M2',
      t0: 10,
      what: 'a 장면에서 말이 빨라졌어요',
      next: 'a 다음에는 숫자 앞에서 쉬세요',
      evidenceLevel: '측정',
      confidenceBadge: '높음',
    });
  });

  it('제목은 그 시각의 장 번호 · 사람 말로 바꾼 장면 종류, 확실도는 높음·보통 — 메시지 ID·엔진 용어는 안 씀 (12/3 인서 님)', () => {
    const slideTimeline = {
      ...MOCK_REPORT.slideTimeline!,
      slides: [
        { ...MOCK_REPORT.slideTimeline!.slides[0], page: 7, startSec: 150, endSec: 170 },
        { ...MOCK_REPORT.slideTimeline!.slides[0], page: 8, startSec: 170, endSec: 200 },
      ],
    };
    const result = coachingCards(
      report({
        slideTimeline,
        scenes: scenes({
          cards: [
            { ...card('filler_before_message', 'M1', 161), confidenceBadge: '중' },
            { ...card('quiet_message', 'M2', 175), confidenceBadge: '상' },
            card('new_kind', null, 400),
          ],
        }),
      }),
    );
    expect(result.cards.map((item) => [item.title, item.confidence])).toEqual([
      ['7장 · 핵심 문장 앞 군말', '확실도 보통'],
      ['8장 · 작아진 목소리', '확실도 높음'],
      ['전달', '확실도 높음'],
    ]);
    const text = JSON.stringify(result.cards.map((item) => [item.title, item.what, item.next]));
    expect(text).not.toMatch(/M\d/);
  });

  it('같은 종류 장면이 두 장이어도 key가 겹치지 않음', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('quiet_message', 'M1', 10), card('quiet_message', 'M2', 40)],
        }),
      }),
    );
    expect(new Set(result.cards.map((item) => item.key)).size).toBe(2);
  });

  it('고른 목표와 연결된 장면을 먼저 — 그 장면에 목표와 관측을 붙임', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('a', 'M2', 10), card('b', 'M1', 50)],
          emphasis: [emphasis('M1', 50, { selectedPlan: PAUSE, planObservation: OBSERVED })],
        }),
      }),
    );
    expect(result.cards.map((item) => item.key)).toEqual(['scene-b-50', 'scene-a-10']);
    expect(result.cards[0].plan).toEqual(PAUSE);
    expect(result.cards[0].observation).toEqual(OBSERVED);
    expect(result.cards[1].plan).toBeNull();
  });

  it('고른 목표가 안 됐는데(NOT_OBSERVED) 장면 카드가 없으면 같은 메시지의 선택 결과가 한 칸 — 시각이 없으면 만들지 않음', () => {
    const outcome: CoachingOutcome = {
      messageId: 'M1',
      selectedPlan: PAUSE,
      planObservation: { status: 'NOT_OBSERVED', value: 0.2, unit: '초', reason: null },
      t0: null,
      t1: null,
    };
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('a', 'M2', 10), card('b', 'M4', 50), card('c', 'M5', 90)],
          coachingOutcomes: [outcome],
        }),
      }),
    );
    expect(result.cards).toHaveLength(3);
    expect(result.cards[0]).toMatchObject({
      source: 'plan',
      messageId: 'M1',
      t0: null,
      t1: null,
      // 메시지 글은 리포트의 메시지 목록에서
      messageText: '6개월 안에 전환',
      category: '핵심 문장',
      headline: '고른 쉼 지키기',
      description: PAUSE.instruction,
      // 이번 회차만 말함 — '이번에도'라고 하지 않음 (#327 승민 님 2)
      planNote: '고른 목표 · 이번엔 안 됐어요 0.2초',
    });
    expect(result.cards.map((item) => item.key)).toEqual(['plan-M1', 'scene-a-10', 'scene-b-50']);
  });

  it('확인 못 한(UNAVAILABLE) 선택 결과도 엔진 장면 뒤로 (#327 승민 님 4)', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('a', 'M2', 10), card('b', 'M4', 50)],
          coachingOutcomes: [
            {
              messageId: 'M1',
              selectedPlan: PAUSE,
              planObservation: {
                status: 'UNAVAILABLE',
                value: null,
                unit: null,
                reason: '정렬 실패',
              },
              t0: null,
              t1: null,
            },
          ],
        }),
      }),
    );
    expect(result.cards.map((item) => item.key)).toEqual(['scene-a-10', 'scene-b-50', 'plan-M1']);
    expect(result.cards[2].planNote).toBe('고른 목표 · 확인 못 함 (정렬 실패)');
  });

  it('몸·시선 근거 장면(고개·슬라이드 읽기·가리키기)은 뒤로 (F11, #327 승민 님 5)', () => {
    const result = coachingCards(
      report({
        scenes: scenes({ cards: [card('reading', null, 10), card('quiet_message', 'M2', 50)] }),
      }),
    );
    expect(result.cards.map((item) => item.category)).toEqual(['발표 톤', '시선']);
  });

  it('고른 목표에 붙은 몸·시선 장면도 뒤로 — 목표는 그대로 붙임 (F11, #327 지원 님)', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('promise', 'M1', 10), card('quiet_message', 'M2', 50)],
          emphasis: [emphasis('M1', 10, { selectedPlan: PAUSE, planObservation: OBSERVED })],
        }),
      }),
    );
    expect(result.cards.map((item) => item.category)).toEqual(['발표 톤', '시선']);
    expect(result.cards[1].plan).toEqual(PAUSE);
  });

  it('분류·아이콘·행동 제목은 장면 종류별 규칙, 설명은 엔진의 다음 행동 문장', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [
            card('filler_before_message', 'M1', 10),
            card('quiet_message', 'M2', 50),
            card('FILLER', null, 90),
          ],
        }),
      }),
    );
    expect(result.cards.map((item) => [item.category, item.icon, item.headline])).toEqual([
      ['핵심 문장', 'mic', '핵심 문장은 “음” 없이'],
      ['발표 톤', 'bars', '결론에 힘 싣기'],
      ['군말', 'pause', '‘음, 어’ 대신 잠깐 쉬기'],
    ]);
    expect(result.cards[0].description).toBe('filler_before_message 다음에는 숫자 앞에서 쉬세요');
    // 엔진이 잰 것 밖의 해석은 쓰지 않음 (#327 승민 님 3·5)
    const text = JSON.stringify(result.cards.map((item) => [item.headline, item.description]));
    expect(text).not.toMatch(/심사위원|의심|변명|안 들렸/);
  });

  it('장면 없이 목표대로 한(OBSERVED) 선택 결과는 엔진 장면 뒤로 — 고칠 장면을 밀어내지 않음 (#327 은주 님)', () => {
    const outcome = (messageId: string): CoachingOutcome => ({
      messageId,
      selectedPlan: PAUSE,
      planObservation: OBSERVED,
      t0: 10,
      t1: 15,
    });
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('a', 'M4', 50), card('b', 'M5', 90)],
          coachingOutcomes: [outcome('M1'), outcome('M2'), outcome('M3')],
        }),
      }),
    );
    expect(result.cards.map((item) => item.key)).toEqual(['scene-a-50', 'scene-b-90', 'plan-M1']);
  });

  it('메시지 ID나 고른 목표가 없는 선택 결과는 건너뜀 — 화면이 멈추지 않음 (#343 리뷰)', () => {
    // 서버는 엔진이 칸을 빼먹은 행도 null로 그대로 보냄 (타입에는 null이 없음)
    const broken = [
      { messageId: null, selectedPlan: PAUSE, planObservation: OBSERVED, t0: null, t1: null },
      { messageId: 'M2', selectedPlan: null, planObservation: null, t0: null, t1: null },
      { messageId: 'M1', selectedPlan: PAUSE, planObservation: OBSERVED, t0: null, t1: null },
      { messageId: 'M3', selectedPlan: PAUSE, planObservation: OBSERVED, t0: null, t1: null },
    ] as unknown as CoachingOutcome[];
    const view = report({ scenes: scenes({ coachingOutcomes: broken }) });

    expect(() => coachingCards(view)).not.toThrow();
    const withPlan = messageRows(view).filter((row) => row.plan !== null);
    expect(withPlan.map((row) => row.messageId)).toEqual(['M1', 'M3']);
  });

  it('메시지가 같으면 한 번만 — 장면 두 장·emphasis와 outcome이 같은 메시지여도', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('a', 'M2', 10), card('b', 'M2', 40)],
          emphasis: [
            emphasis('M3', 70, { selectedPlan: PAUSE, planObservation: OBSERVED }),
            emphasis('M3', 75, { selectedPlan: PAUSE, planObservation: OBSERVED }),
          ],
          coachingOutcomes: [
            { messageId: 'M3', selectedPlan: PAUSE, planObservation: OBSERVED, t0: 70, t1: 75 },
          ],
        }),
      }),
    );
    // M3는 목표대로 해서(OBSERVED) 장면 뒤로, 그래도 한 장만
    expect(result.cards.map((item) => item.key)).toEqual(['scene-a-10', 'plan-M3']);
    expect(result.cards[1].t0).toBe(70);
  });

  it('메시지 없는 장면은 구간이 같을 때만 한 번으로', () => {
    const same = { ...card('b', null, 10) };
    const result = coachingCards(
      report({ scenes: scenes({ cards: [card('a', null, 10), same, card('c', null, 30)] }) }),
    );
    expect(result.cards.map((item) => item.key)).toEqual(['scene-a-10', 'scene-c-30']);
  });

  it('옛 리포트(scenes 없음)는 기존 요약 규칙(deliveryVerdict)을 3장 안에서', () => {
    const result = coachingCards(
      report({
        scenes: undefined,
        header: { ...MOCK_REPORT.header, overSec: 0 },
        alerts: [
          IMPROVE,
          { ...IMPROVE, startSec: 60 },
          { ...IMPROVE, code: 'FILLER', startSec: 80 },
          { ...IMPROVE, code: 'GAZE_AWAY', startSec: 90 },
          { ...IMPROVE, code: 'BODY_SWAY', startSec: 100 },
        ],
      }),
    );
    expect(result.cards.length).toBeLessThanOrEqual(3);
    expect(result.cards.every((item) => item.source === 'summary')).toBe(true);
    expect(result.cards[0].what).toContain('말이 빨라서 2번');
    expect(result.cards[0].messageId).toBeNull();
    expect(result.cards[0].t0).toBeNull();
  });

  it('장면 칸은 있어도 카드·목표가 없으면 요약 규칙으로', () => {
    const result = coachingCards(
      report({ scenes: scenes({ emphasis: [emphasis('M1', 10)] }), alerts: [IMPROVE] }),
    );
    expect(result.cards.length).toBeGreaterThan(0);
    expect(result.cards.every((item) => item.source === 'summary')).toBe(true);
    expect(result.cards.some((item) => item.what.includes('말이 빨라서 1번'))).toBe(true);
  });

  it('근거가 하나도 없으면 빈 상태 (카드 0장)', () => {
    const result = coachingCards(
      report({
        scenes: null,
        alerts: [],
        header: { ...MOCK_REPORT.header, overSec: 0 },
        metricRange: { ...MOCK_REPORT.metricRange, outside: [] },
        evidence: { ...MOCK_REPORT.evidence, habits: null },
      }),
    );
    expect(result.cards).toEqual([]);
  });

  it('찍기 점검에서 확인 안 된 것은 측정 보류 이유로 남김 (참고용은 뺌)', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('a', 'M2', 10)],
          captureCheck: {
            badge: '일부 보류',
            items: [
              {
                kind: 'face',
                ok: false,
                value: null,
                message: '얼굴이 화면 밖이었어요',
                informational: false,
              },
              {
                kind: 'light',
                ok: null,
                value: null,
                message: '조명은 참고만',
                informational: true,
              },
              { kind: 'audio', ok: true, value: null, message: '소리 좋음', informational: false },
            ],
          },
        }),
      }),
    );
    expect(result.holds).toEqual(['얼굴이 화면 밖이었어요']);
  });

  it('화면 글자에 단서 세 숫자(4·2·0 같은 n/m)를 쓰지 않음', () => {
    const result = coachingCards(
      report({
        scenes: scenes({
          cards: [card('a', 'M2', 10)],
          emphasis: [emphasis('M2', 10, { selectedPlan: PAUSE, planObservation: OBSERVED })],
        }),
      }),
    );
    const text = JSON.stringify(result.cards.map((item) => [item.what, item.next]));
    expect(text).not.toMatch(/\d\/\d/);
  });
});

describe('observationText — 고른 목표의 관측', () => {
  it('관측됨·안 보임·판단 보류를 각각', () => {
    expect(
      observationText({ status: 'OBSERVED', value: 3.54, unit: 'dB', reason: null }),
    ).toContain('주변 대비 +3.54 dB');
    expect(
      observationText({ status: 'NOT_OBSERVED', value: -1.25, unit: 'dB', reason: null }),
    ).toContain('주변 대비 -1.25 dB');
    expect(
      observationText({ status: 'NOT_OBSERVED', value: 2.9996, unit: 'dB', reason: null }),
    ).toContain('주변 대비 +2.99 dB');
    expect(observationText(OBSERVED)).toBe('목표대로 했어요 · 0.7초');
    expect(observationText({ status: 'NOT_OBSERVED', value: 0.21, unit: '초', reason: null })).toBe(
      '이번에는 보이지 않았어요 · 0.2초',
    );
    expect(
      observationText({
        status: 'UNAVAILABLE',
        value: null,
        unit: null,
        reason: '소리가 겹쳤어요',
      }),
    ).toBe('판단 보류 · 소리가 겹쳤어요');
    expect(observationText({ status: 'UNAVAILABLE', value: null, unit: null, reason: null })).toBe(
      '판단 보류 · 확인할 근거가 부족해요',
    );
    expect(observationText({ status: 'OBSERVED', value: true, unit: null, reason: null })).toBe(
      '목표대로 했어요',
    );
  });
});

describe('contextLabel — 그 회차에 쓴 기준', () => {
  it('request → 설득형, engagement → 청중 참여형, 그 밖·옛 리포트 → 공통', () => {
    expect(contextLabel(['request'])).toBe('설득형 기준');
    expect(contextLabel(['engagement'])).toBe('청중 참여형 기준');
    expect(contextLabel([])).toBe('공통 기준');
    expect(contextLabel(undefined)).toBe('공통 기준');
  });
});

describe('checkRows — 유형별 확인 항목', () => {
  const base: StructureCheck = {
    id: 'P1',
    label: '청중에게 질문',
    pass: true,
    quote: '여러분은 어떻게 생각하세요?',
    rejected: '',
    delivered: null,
    total: null,
  };

  it('P1 뒤 쉼: 0초·양수·null을 각각 (0초도 잰 값)', () => {
    const rows = checkRows(
      report({
        items: [
          {
            ...MOCK_REPORT.items[4],
            checks: [
              { ...base, waitAfterSec: 0 },
              { ...base, id: 'P1b', waitAfterSec: 2.44 },
              { ...base, id: 'P1c', waitAfterSec: null },
            ],
          },
        ],
      }),
    );
    expect(rows.map((row) => row.wait)).toEqual([
      '질문 뒤 바로 이어 말했어요 (0초)',
      '질문 뒤 2.4초 기다렸어요',
      '질문 뒤 쉼은 재지 못했어요',
    ]);
  });

  it('손짓 근거는 같은 인용, 메시지, 시각이 하나로 연결될 때만 보여 준다', () => {
    const msg = { id: 'M1', text: '요청', quote: base.quote, startSec: 10, reason: null };
    const span = emphasis('M1', 10, {
      cues: { loud: null, pauseAfter: null, pitch: null, gesture: true },
    });
    const view = report({
      scenes: scenes({ emphasis: [span] }),
      evidence: {
        ...MOCK_REPORT.evidence,
        messages: { delivered: [msg], missed: [], total: 1 },
      },
    });
    const row = checkRows(report({ items: [{ ...MOCK_REPORT.items[4], checks: [base] }] }))[0];
    expect(strategyScene(view, row)).toEqual({ startSec: 10, gesture: true });
    expect(
      strategyScene({ ...view, scenes: scenes({ emphasis: [emphasis('M1', 5)] }) }, row),
    ).toEqual({ startSec: 10, gesture: false });
    expect(
      strategyScene(
        {
          ...view,
          evidence: {
            ...view.evidence,
            messages: {
              delivered: [msg, { ...msg, startSec: 22 }],
              missed: [],
              total: 2,
            },
          },
        },
        row,
      ),
    ).toBeNull();
  });

  it('P2 pass=null은 청중 반응 판단 보류, 감점 없음', () => {
    const rows = checkRows(
      report({
        items: [
          {
            ...MOCK_REPORT.items[4],
            checks: [{ ...base, id: 'P2', label: '청중 반응', pass: null }],
          },
        ],
      }),
    );
    expect(rows[0]).toMatchObject({ status: '판단 보류', tone: 'neutral', wait: null });
    expect(rows[0].note).toBe('혼자 찍은 연습이라 청중 반응은 확인할 수 없어요. 점수에서 빼요.');
  });

  it('충족·미충족, 충족이 아니면 엔진이 인정하지 않은 이유, 옛 리포트(checks 없음)는 빈 목록', () => {
    const rows = checkRows(
      report({
        items: [
          {
            ...MOCK_REPORT.items[4],
            checks: [
              { ...base, id: 'R1', pass: true, rejected: '쓰지 않는 글' },
              { ...base, id: 'R2', pass: false, quote: '', rejected: '근거 숫자가 없어요' },
            ],
          },
        ],
      }),
    );
    expect(rows.map((row) => row.status)).toEqual(['충족', '미충족']);
    expect(rows[0].reason).toBeNull(); // 충족이면 이유를 안 보임
    expect(rows[1]).toMatchObject({ quote: null, reason: '근거 숫자가 없어요' });
    expect(checkRows(report({}))).toEqual([]);
  });

  it('머리의 상태별 개수 — 충족 · 미충족 · 판단 보류 순서, 0개는 뺌', () => {
    const rows = checkRows(
      report({
        items: [
          {
            ...MOCK_REPORT.items[4],
            checks: [
              { ...base, pass: null },
              { ...base, pass: true },
              { ...base, pass: true },
            ],
          },
        ],
      }),
    );
    expect(checkSummary(rows)).toEqual([
      { status: '충족', tone: 'good', count: 2 },
      { status: '판단 보류', tone: 'neutral', count: 1 },
    ]);
  });
});

describe('messageRows — 상세의 메시지별 결과', () => {
  it('메시지마다 시각 또는 보류 사유, 고른 목표 — 단서 숫자는 없음', () => {
    const rows = messageRows(
      report({
        scenes: scenes({
          emphasis: [emphasis('M2', 96, { selectedPlan: PAUSE, planObservation: OBSERVED })],
          coachingOutcomes: [
            {
              messageId: 'M1',
              selectedPlan: PAUSE,
              planObservation: {
                status: 'UNAVAILABLE',
                value: null,
                unit: null,
                reason: '정렬 실패',
              },
              t0: null,
              t1: null,
            },
          ],
        }),
      }),
    );
    expect(rows.map((row) => row.messageId)).toEqual(['M1', 'M2', 'M3', 'M4', 'M5']);
    const [m1, m2, m3, m4] = rows;
    // 목표의 관측은 보류여도, 메시지 판정이 찾은 말한 시각은 실제 값이라 그대로 씀
    expect(m1).toMatchObject({ t0: 42.5, hold: null, plan: PAUSE });
    expect(m1.observation?.reason).toBe('정렬 실패');
    expect(m2).toMatchObject({ t0: 96, hold: null, observed: '문장 뒤에 쉬었어요', plan: PAUSE });
    expect(m3).toMatchObject({ t0: null, hold: '말하지 않은 메시지예요' });
    // emphasis가 없으면 메시지 판정의 말한 시각
    expect(m4).toMatchObject({ t0: 150.2, observed: null, plan: null });
  });

  it('목표를 골랐는데 시각을 하나도 못 찾으면 그 관측의 보류 사유', () => {
    const rows = messageRows(
      report({
        evidence: { ...MOCK_REPORT.evidence, messages: null },
        scenes: scenes({
          coachingOutcomes: [
            {
              messageId: 'M7',
              selectedPlan: PAUSE,
              planObservation: {
                status: 'UNAVAILABLE',
                value: null,
                unit: null,
                reason: '정렬 실패',
              },
              t0: null,
              t1: null,
            },
          ],
        }),
      }),
    );
    expect(rows).toEqual([
      expect.objectContaining({ messageId: 'M7', t0: null, hold: '정렬 실패' }),
    ]);
  });

  it('메시지를 안 정했고 장면도 없으면 빈 목록', () => {
    expect(
      messageRows(report({ evidence: { ...MOCK_REPORT.evidence, messages: null }, scenes: null })),
    ).toEqual([]);
  });
});
