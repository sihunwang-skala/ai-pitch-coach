// 핵심 키워드 카드 — 서버 목록을 못 받으면 추천·추가·지우기를 막고 다시 불러오기만 남김 (#372 지원 님)
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { KeyMessage } from '@/types/api';
import { KeywordsCard } from './components/KeywordsCard';
import type { KeywordList } from './keywordList';

const SAVED: KeyMessage[] = [{ id: 1, text: '직접 쓴 글', source: 'USER', why: null, slide: null }];

function render(listState: KeywordList['state'], keywords: KeyMessage[] = []) {
  return renderToStaticMarkup(
    <KeywordsCard
      keywords={keywords}
      listState={listState}
      isReloading={false}
      onReload={() => undefined}
      isSaving={false}
      isDrafting={false}
      errorMessage={null}
      onAdd={() => undefined}
      onRemove={() => undefined}
      onDraft={() => undefined}
    />,
  );
}

// 버튼 글자(또는 aria-label)로 그 버튼 태그를 찾음
function button(html: string, text: string): string {
  const found = html.match(
    new RegExp(`<button(?:(?!</button>)[\\s\\S])*${text}(?:(?!</button>)[\\s\\S])*</button>`),
  );
  expect(found, `${text} 버튼`).not.toBeNull();
  return found?.[0] ?? '';
}

describe('KeywordsCard', () => {
  it('목록을 못 받았으면(GET 실패) 추가·AI 추천·지우기 버튼이 꺼지고 실패 문구와 다시 불러오기가 보임', () => {
    const html = render('failed', SAVED);
    expect(button(html, '추가')).toContain('disabled');
    expect(button(html, '✦ AI 추천')).toContain('disabled');
    expect(button(html, '지우기')).toContain('disabled');
    expect(html).toContain('핵심 키워드를 불러오지 못했어요.');
    expect(button(html, '다시 불러오기')).not.toContain('disabled');
  });

  it('받는 중이면 버튼이 꺼지고 다시 불러오기는 없음', () => {
    const html = render('loading');
    expect(button(html, '추가')).toContain('disabled');
    expect(button(html, '✦ AI 추천')).toContain('disabled');
    expect(html).not.toContain('다시 불러오기');
  });

  it('받았으면 추가·AI 추천·지우기를 쓸 수 있음', () => {
    const html = render('ready', SAVED);
    expect(button(html, '추가')).not.toContain('disabled');
    expect(button(html, '✦ AI 추천')).not.toContain('disabled');
    expect(button(html, '지우기')).not.toContain('disabled');
    expect(html).not.toContain('불러오지 못했어요');
  });
});
