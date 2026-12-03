// 대본 화면의 장별 사전 코칭 규칙 (W-F6, 작업 명세 C9·F14)
import { describe, expect, it } from 'vitest';
import type { CoachingPlanView, ScriptKeyword } from '@/types/api';
import { KIND_LABEL, planState, slideMessages, visibleCandidates } from './coachingPlanRules';

const KEYWORDS: ScriptKeyword[] = [
  { id: 11, text: '보안 인증', slideNos: [], messageId: 'M1' },
  { id: 12, text: 'TCO 30% 절감', slideNos: [3, 14], messageId: 'M2' },
  // 엔진 W-E1: 지운 번호(M3)를 다시 쓰지 않아 목록 순서와 ID가 다름
  { id: 13, text: '무중단 전환', slideNos: [7], messageId: 'M4' },
  { id: 14, text: '24시간 관제', slideNos: [9], messageId: null }, // 엔진 ID를 아직 못 받은 키워드
  { id: 15, text: '전담 PM', slideNos: [9] }, // 예전 백엔드 — 칸 없음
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

  it('엔진 ID가 없으면(null·칸 없음) 그 키워드의 사전 코칭은 받지 않음 (#330 은주 님)', () => {
    expect(slideMessages(KEYWORDS, 9)).toEqual([]);
  });
});

describe('visibleCandidates — 12/4 시연은 쉼(PAUSE) 한 가지부터', () => {
  it('쉼만 보여 줌', () => {
    expect(visibleCandidates(plan({}))).toEqual([PAUSE]);
  });

  it('이미 고른 것은 다른 종류여도 보여 줌 (고른 걸 숨기지 않음)', () => {
    expect(visibleCandidates(plan({ selected: VOLUME }))).toEqual([PAUSE, VOLUME]);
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

  it('근거·후보가 없으면 empty, 고른 게 있으면 selected, 아니면 open', () => {
    expect(planState(plan({ candidates: [VOLUME] }), 7, false)).toBe('empty');
    expect(planState(plan({ candidates: [] }), 7, false)).toBe('empty');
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
