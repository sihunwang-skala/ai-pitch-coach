// 대본 화면의 장별 사전 코칭 규칙 (W-F6, 작업 명세 C9·F14)
import { describe, expect, it } from 'vitest';
import type { CoachingPlanView, ScriptKeyword } from '@/types/api';
import { KIND_LABEL, planState, slideMessages, visibleCandidates } from './coachingPlanRules';

const KEYWORDS: ScriptKeyword[] = [
  // 대본 어디에도 없고 엔진이 정한 장도 없음 → 어느 장에도 안 뜸
  { id: 11, text: '보안 인증', slideNos: [], coachingSlideNo: null, messageId: 'M1' },
  // 여러 장에 들어 있어도 사전 코칭은 백엔드가 고른 한 장(첫 장)에만
  { id: 12, text: 'TCO 30% 절감', slideNos: [3, 14], coachingSlideNo: 3, messageId: 'M2' },
  // 엔진 W-E1: 지운 번호(M3)를 다시 쓰지 않아 목록 순서와 ID가 다름
  { id: 13, text: '무중단 전환', slideNos: [7], coachingSlideNo: 7, messageId: 'M4' },
  // 엔진이 고쳐 쓴 메시지 — 대본에 글자 그대로 없지만(slideNos []) 엔진이 정한 11장에 뜸 (백엔드 #378)
  { id: 16, text: '전 구간 데이터 암호화', slideNos: [], coachingSlideNo: 11, messageId: 'M6' },
  // 엔진 ID를 아직 못 받은 키워드
  { id: 14, text: '24시간 관제', slideNos: [9], coachingSlideNo: 9, messageId: null },
  { id: 15, text: '전담 PM', slideNos: [9], coachingSlideNo: 9 }, // 예전 백엔드 — messageId 칸 없음
];

const PAUSE = { kind: 'PAUSE' as const, instruction: '한 박자 쉬기', anchorText: '무중단 전환' };
const VOLUME = { kind: 'VOLUME' as const, instruction: '크게', anchorText: '멈추지 않습니다' };

function plan(partial: Partial<CoachingPlanView>): CoachingPlanView {
  return {
    revision: 'r1',
    slideNo: 7,
    sourceQuote: '무중단 전환 절차를 적용한다',
    scriptQuote: '저희는 무중단 전환 절차를 적용해',
    candidates: [PAUSE, VOLUME],
    selected: null,
    ...partial,
  };
}

describe('slideMessages — 이 장에 들어간 메시지', () => {
  it('메시지 ID는 백엔드가 준 엔진 ID 그대로 (목록 순서로 만들지 않음), 이 장에 있는 것만', () => {
    expect(slideMessages(KEYWORDS, 7)).toEqual([{ messageId: 'M4', text: '무중단 전환' }]);
    expect(slideMessages(KEYWORDS, 3)).toEqual([{ messageId: 'M2', text: 'TCO 30% 절감' }]);
    expect(slideMessages(KEYWORDS, 5)).toEqual([]);
  });

  it('slideNos가 []여도 coachingSlideNo가 있으면 그 장에 뜸 — 대본에 글자 그대로 없는 엔진 메시지 (백엔드 #378)', () => {
    expect(slideMessages(KEYWORDS, 11)).toEqual([
      { messageId: 'M6', text: '전 구간 데이터 암호화' },
    ]);
  });

  it('장은 coachingSlideNo 하나만 따름 — slideNos의 다른 장에는 안 뜨고, null이면 어느 장에도 안 뜸', () => {
    expect(slideMessages(KEYWORDS, 14)).toEqual([]);
    for (const slideNo of [1, 2, 4, 6, 8, 10, 12]) {
      expect(slideMessages(KEYWORDS, slideNo)).toEqual([]);
    }
  });

  it('#378 전 응답(coachingSlideNo 칸 없음)은 예전처럼 slideNos의 장에 뜸 (#380 지원 님 리뷰)', () => {
    const old: ScriptKeyword[] = [
      { id: 21, text: '하루 380통 감소', slideNos: [4], messageId: 'M2' },
      { id: 22, text: '두 장에 걸친 메시지', slideNos: [5, 6], messageId: 'M3' },
      { id: 23, text: '대본에 없는 메시지', slideNos: [], messageId: 'M5' },
    ];
    expect(slideMessages(old, 4)).toEqual([{ messageId: 'M2', text: '하루 380통 감소' }]);
    expect(slideMessages(old, 5)).toEqual([{ messageId: 'M3', text: '두 장에 걸친 메시지' }]);
    expect(slideMessages(old, 6)).toEqual([{ messageId: 'M3', text: '두 장에 걸친 메시지' }]);
    for (const slideNo of [1, 2, 3, 7]) expect(slideMessages(old, slideNo)).toEqual([]);
  });

  it('coachingSlideNo가 null이면 slideNos에 장이 있어도 숨김 — 칸 없음(undefined)과 다름', () => {
    const hidden: ScriptKeyword[] = [
      { id: 24, text: '하루 380통 감소', slideNos: [4], coachingSlideNo: null, messageId: 'M2' },
    ];
    expect(slideMessages(hidden, 4)).toEqual([]);
  });

  it('엔진 ID가 없으면(null·칸 없음) 그 키워드의 사전 코칭은 받지 않음 (#330 은주 님)', () => {
    expect(slideMessages(KEYWORDS, 9)).toEqual([]);
  });
});

describe('visibleCandidates', () => {
  it('쉼과 음량 후보만 보여 줌', () => {
    const pitch = { ...VOLUME, kind: 'PITCH' as const };
    expect(visibleCandidates(plan({ candidates: [PAUSE, VOLUME, pitch] }))).toEqual([
      PAUSE,
      VOLUME,
    ]);
  });

  it('이미 고른 것은 다른 종류여도 보여 줌 (고른 걸 숨기지 않음)', () => {
    const pitch = { ...VOLUME, kind: 'PITCH' as const };
    expect(visibleCandidates(plan({ candidates: [pitch], selected: pitch }))).toEqual([pitch]);
  });
});

describe('planState — 메시지 한 줄의 상태', () => {
  it('받는 중·실패', () => {
    expect(planState(undefined, 7, false)).toBe('loading');
    expect(planState(undefined, 7, true)).toBe('error');
  });

  it('서버가 다른 장(또는 장 없음)이라고 하면 이 장에서 안 보여 줌 — 장을 추측하지 않음', () => {
    expect(planState(plan({ slideNo: 14 }), 7, false)).toBe('hidden');
    expect(planState(plan({ slideNo: null }), 7, false)).toBe('hidden');
  });

  it('보여 줄 후보가 없으면 숨김(hidden), 고른 게 있으면 selected, 아니면 open', () => {
    expect(planState(plan({ candidates: [VOLUME] }), 7, false)).toBe('open');
    expect(planState(plan({ candidates: [] }), 7, false)).toBe('hidden');
    expect(planState(plan({ selected: PAUSE }), 7, false)).toBe('selected');
    expect(planState(plan({}), 7, false)).toBe('open');
  });
});

describe('KIND_LABEL', () => {
  it('다섯 종류 모두 한국어 이름', () => {
    expect(Object.keys(KIND_LABEL).sort()).toEqual([
      'GESTURE',
      'PAUSE',
      'PITCH',
      'SLOWER',
      'VOLUME',
    ]);
    expect(KIND_LABEL.PAUSE).toBe('쉼');
  });
});
