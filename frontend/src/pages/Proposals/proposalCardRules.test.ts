import { describe, expect, it } from 'vitest';
import { cardStepState } from './proposalCardRules';

const states = (currentStep: 1 | 2 | 3 | 4, scriptImported: boolean, qaPracticed = false) =>
  [1, 2, 3, 4].map((stepNo) => cardStepState(stepNo, { currentStep, scriptImported, qaPracticed }));

describe('cardStepState', () => {
  it('발표 대본을 안 올렸으면 ② 발표 스크립트는 지나와도 ✓가 없음', () => {
    expect(states(3, false)).toEqual(['done', 'passed', 'current', 'todo']);
    expect(states(4, false)).toEqual(['done', 'passed', 'done', 'current']);
  });

  it('발표 대본을 올렸으면 ② 발표 스크립트에 ✓, 지금 단계는 그대로', () => {
    expect(states(3, true)).toEqual(['done', 'done', 'current', 'todo']);
    expect(states(4, true)).toEqual(['done', 'done', 'done', 'current']);
    expect(states(1, true)).toEqual(['current', 'done', 'todo', 'todo']);
  });

  it('질의응답 연습을 했으면 ④에도 ✓ — 제안 홈과 같음 (12/4 인서 님)', () => {
    expect(states(4, false, true)).toEqual(['done', 'passed', 'done', 'done']);
    expect(states(4, true, true)).toEqual(['done', 'done', 'done', 'done']);
  });
});
