// 발표 점수 칸: 채점 기준이 다른 두 회차는 화살표 없이 나란히 + '채점 기준 다름' (#420 지원 님)
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { MOCK_COMPARE } from '@/mocks/compare';
import type { CompareRound } from '@/types/api';
import { ScoreCompareCard } from './ScoreCompareCard';

const [first, second, third] = MOCK_COMPARE.rounds as CompareRound[];

function render(rounds: CompareRound[], from: CompareRound, to: CompareRound) {
  const noop = () => {};
  return renderToStaticMarkup(
    <ScoreCompareCard
      rounds={rounds}
      pair={{ from, to }}
      onChangeFrom={noop}
      onChangeTo={noop}
      onQuick={noop}
    />,
  );
}

// 발표 점수 칸만 (꺾은선 글자와 섞이지 않게)
function totals(html: string): string {
  return html.slice(html.indexOf('발표 점수'), html.indexOf('<ul'));
}

describe('ScoreCompareCard — 채점 기준', () => {
  it('기준이 같으면 화살표와 차이 칩, 점선 뜻은 없음', () => {
    const html = render([first, second, third], first, third);
    expect(totals(html)).toContain('→');
    expect(totals(html)).toContain('+9점');
    expect(html).not.toContain('채점 기준 다름');
    expect(html).not.toContain('채점 기준이 바뀐 구간');
  });

  it('기준이 다르면 화살표 없이 나란히, 차이 대신 채점 기준 다름', () => {
    const updated = { ...third, rubricVersion: '1.1+msg' };
    const html = render([first, second, updated], first, updated);
    expect(totals(html)).not.toContain('→');
    expect(totals(html)).not.toContain('점</span>');
    expect(totals(html)).toContain('채점 기준 다름');
    // 꺾은선에 점선이 있으니 그 뜻을 적음
    expect(html).toContain('채점 기준이 바뀐 구간');
  });

  it('비교하는 두 회차는 같아도 다른 회차 사이에 점선이 있으면 그 뜻은 적음', () => {
    const updated = { ...third, rubricVersion: '1.1+msg' };
    const html = render([first, second, updated], first, second);
    expect(html).not.toContain('채점 기준 다름');
    expect(html).toContain('채점 기준이 바뀐 구간');
  });
});
