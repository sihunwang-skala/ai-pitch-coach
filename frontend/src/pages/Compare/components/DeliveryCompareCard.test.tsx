// 발표 지표 비교: 한 회차만 못 잰 지표는 칸을 남기고 그 회차를 '–'로, 두 회차 다 못 잰 지표만 칸을 뺌
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { MOCK_COMPARE } from '@/mocks/compare';
import type { CompareRound } from '@/types/api';
import { fillerCompare, gazeCompare, keywordCompare, timeCompare } from '../compareRules';
import { DeliveryCompareCard } from './DeliveryCompareCard';

const [first, , third] = MOCK_COMPARE.rounds as CompareRound[];

function render(from: CompareRound, to: CompareRound) {
  const pair = { from, to };
  return renderToStaticMarkup(
    <DeliveryCompareCard
      fromNo={from.attemptNo}
      toNo={to.attemptNo}
      time={timeCompare(pair, 15)}
      filler={fillerCompare(pair)}
      gaze={gazeCompare(pair, 0.6)}
      keyword={keywordCompare(pair)}
    />,
  );
}

describe('DeliveryCompareCard — 못 잰 지표', () => {
  it('한 회차만 시선을 못 쟀으면 칸은 남고 그 회차는 –, 변화·목표 칩은 없음', () => {
    const html = render({ ...first, gazeRatio: null }, third);
    expect(html).toContain('시선 유지');
    expect(html).toContain('>–<');
    expect(html).toContain('68%');
    expect(html).not.toContain('+13%p');
    expect(html).not.toContain('달성');
  });

  it('두 회차 다 시선을 못 쟀으면 그 칸만 뺌', () => {
    const html = render({ ...first, gazeRatio: null }, { ...third, gazeRatio: null });
    expect(html).not.toContain('시선 유지');
    expect(html).toContain('군말');
  });

  it('두 회차 다 키워드가 없어도 핵심 키워드 칸은 두고 없다고 알림', () => {
    const html = render({ ...first, keywords: null }, { ...third, keywords: null });
    expect(html).toContain('핵심 키워드');
    expect(html).toContain('비교할 핵심 키워드가 없어요');
  });

  it('두 회차 다 아무 지표도 못 쟀으면 카드를 뺌', () => {
    const empty = { durationSec: null, fillerCount: null, gazeRatio: null, keywords: null };
    expect(render({ ...first, ...empty }, { ...third, ...empty })).toBe('');
  });
});
