// 다음 단계 카드 — 빠진 자료가 있으면 버튼은 꺼진 모양만, 주황 안내는 눌렀을 때만 잠깐 (12/4 인서 님)
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router';
import { expect, it } from 'vitest';
import { NextStepCard } from './components/NextStepCard';

function render() {
  return renderToStaticMarkup(
    <MemoryRouter>
      <NextStepCard
        proposalId={7}
        documents={[]}
        requirement={{ strategy: 'ENGAGEMENT', hasScript: false }}
      />
    </MemoryRouter>,
  );
}

it('빠진 자료가 있어도 처음에는 주황 안내를 띄우지 않고, 버튼은 눌러서 이유를 볼 수 있게 꺼진 모양으로만 둔다', () => {
  const html = render();
  expect(html).not.toContain('할 수 있어요');
  expect(html.match(/aria-disabled="true"/g)).toHaveLength(2);
  // 진짜 disabled면 눌러도 아무 일이 없어서 이유를 띄울 수 없음
  expect(html).not.toMatch(/<button[^>]* disabled=""/);
});
