// 유형 선택지 이름·예시가 12/3 작업 명세 C1과 필수 자료에 맞는지
import { describe, expect, it } from 'vitest';
import { requiredDocuments } from '@/pages/Documents/documentRows';
import { STRATEGIES, STRATEGY_META } from './presentationStrategy';

describe('STRATEGY_META', () => {
  it('설득형은 "설득형 제안 발표", 청중 참여형은 강의·교육·워크숍', () => {
    expect(STRATEGY_META.PERSUASIVE.label).toBe('설득형 제안 발표');
    expect(STRATEGY_META.ENGAGEMENT.label).toBe('청중 참여형 발표');
    expect(STRATEGY_META.ENGAGEMENT.examples).toBe('강의·교육·워크숍');
  });

  it('드롭다운에 보이는 선택지에는 투자 피칭 예시가 없음', () => {
    for (const strategy of STRATEGIES) {
      const { label, examples } = STRATEGY_META[strategy];
      expect(`${label} (${examples})`).not.toContain('투자');
    }
  });

  it('RFP가 필수인 전략만 예시에 RFP를 적음', () => {
    for (const strategy of STRATEGIES) {
      const needsRfp = requiredDocuments(strategy, 'rehearsal').rfp;
      expect(STRATEGY_META[strategy].examples.includes('RFP')).toBe(needsRfp);
    }
  });
});
