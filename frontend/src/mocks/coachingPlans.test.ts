// src/mocks/coachingPlans.test.ts — 가짜 데이터도 백엔드 #378처럼 사전 코칭 장을 coachingSlideNo로 맞추는지
import { describe, expect, it } from 'vitest';
import { mockGetCoachingPlan } from './coachingPlans';
import { mockGetScript } from './script';

describe('개발용 사전 코칭 장', () => {
  it('대본에 글자 그대로 없는 메시지도 엔진이 정한 장에 뜨고, coaching-plan의 slideNo와 같음', async () => {
    const script = await mockGetScript(1);
    const encrypted = script.keywords.find((item) => item.text === '전 구간 데이터 암호화');
    expect(encrypted).toMatchObject({ slideNos: [], coachingSlideNo: 11 });
    const plan = await mockGetCoachingPlan(1, encrypted?.messageId ?? '');
    expect(plan.slideNo).toBe(11);
    expect(plan.scriptQuote).toBe('데이터는 전송 구간과 저장 구간 모두 암호화합니다.');
  });

  it('글이 들어간 키워드는 들어간 첫 장, coaching-plan의 slideNo와 같음', async () => {
    const script = await mockGetScript(1);
    for (const item of script.keywords) {
      if (item.slideNos.length > 0) expect(item.coachingSlideNo).toBe(item.slideNos[0]);
      if (item.messageId == null) continue;
      const plan = await mockGetCoachingPlan(1, item.messageId);
      expect(plan.slideNo).toBe(item.coachingSlideNo);
    }
  });
});
