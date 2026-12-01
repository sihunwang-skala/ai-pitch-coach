// pages/Rehearsal/components/analysisTips.test.tsx — 분석 중 창에 어떤 이용 팁을 보여 줄지 (#174 승민 님)
import { describe, expect, it } from 'vitest';
import { getAnalysisTips } from './analysisTips';

describe('getAnalysisTips', () => {
  it('질의응답 연습을 열 수 있으면 질의응답 팁부터 보여 준다', () => {
    expect(getAnalysisTips(true).map((tip) => tip.id)).toEqual(['qa', 'proposal', 'seek']);
  });

  it('첫 리허설을 분석하는 중이라 질의응답이 잠겨 있으면 질의응답 팁을 뺀다', () => {
    expect(getAnalysisTips(false).map((tip) => tip.id)).toEqual(['proposal', 'seek']);
  });
});
