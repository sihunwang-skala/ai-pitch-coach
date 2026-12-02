// pages/Rehearsal/components/analysisTips.test.tsx — 분석 중 창에 어떤 이용 팁을 어떤 순서로 보여 줄지 (#174 승민 님)
import { describe, expect, it } from 'vitest';
import { getAnalysisTips } from './analysisTips';

// 맨 처음 팁 다음에 돌아가는 팁 순서
const REST = [
  'qa-start',
  'qa-answer',
  'qa-panel',
  'qa-followup-same',
  'qa-silence',
  'qa-repeat',
  'qa-my-question',
  'qa-next-round',
  'coach',
  'coach-insert',
  'seek',
  'first-time',
  'keywords',
  'script',
  'rehearsal-mode',
  'rehearsal-countdown',
  'rehearsal-over',
  'compare',
  'export',
  'proposal',
];

describe('getAnalysisTips', () => {
  it('질의응답 연습을 열 수 있으면 질의응답(꼬리질문) 연습을 권하는 팁부터 보여 준다', () => {
    expect(getAnalysisTips('open').map((tip) => tip.id)).toEqual(['qa-now', ...REST]);
  });

  it('첫 리허설을 분석하는 중이라 잠겨 있으면 "지금 해 보세요" 대신 "끝나면 열려요" 팁이 맨 앞에 온다', () => {
    const ids = getAnalysisTips('locked').map((tip) => tip.id);
    expect(ids).toEqual(['qa-unlock', ...REST]);
    expect(ids).not.toContain('qa-now');
  });

  it('회차 목록을 아직 못 받았으면 어느 쪽인지 몰라서 맨 처음 팁을 빼 둔다', () => {
    expect(getAnalysisTips('unknown').map((tip) => tip.id)).toEqual(REST);
  });

  it('제안서 팁은 맨 뒤에 온다', () => {
    for (const access of ['open', 'locked', 'unknown'] as const) {
      expect(getAnalysisTips(access).at(-1)?.id).toBe('proposal');
    }
  });

  it('팁 id는 겹치지 않는다 (화면에서 key로 씀)', () => {
    const ids = getAnalysisTips('open').map((tip) => tip.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
