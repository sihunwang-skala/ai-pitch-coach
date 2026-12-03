// 자료 올리기 '발표 대본' 줄 — 캐시에 넣은 스크립트 응답(importedFile)으로 그린 모양을 확인
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import type { ScriptImportedFile, ScriptView } from '@/types/api';
import { ScriptImportRow } from './components/ScriptImportRow';

function view(importedFile: ScriptImportedFile | null): ScriptView {
  return {
    slides: [],
    slidesKey: '3-v1',
    keywords: [],
    estimatedTotalSec: 0,
    limitSec: null,
    importedFile,
  };
}

function render(script: ScriptView) {
  const client = new QueryClient();
  client.setQueryData(queryKeys.script(1), script);
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <ScriptImportRow proposalId={1} hasSlides disabled={false} required={false} />
    </QueryClientProvider>,
  );
}

describe('ScriptImportRow', () => {
  it('올린 대본 기록이 있으면 다른 문서처럼 파일 이름·올린 때와 ✕를 보여 줌', () => {
    const html = render(view({ fileName: '발표대본.docx', importedAt: '2026-12-04T14:20:00' }));
    expect(html).toContain('발표대본.docx · 12.04 14:20');
    expect(html).toContain('aria-label="발표 대본 (선택) 발표대본.docx 지우기"');
    expect(html).not.toContain('스크립트에서 보기');
    expect(html).not.toContain('다시 올리기');
    expect(html).not.toContain('발표 대본 (선택) 올리기');
  });

  it('기록이 없으면 점선 칸으로 올리기를 보여 줌', () => {
    const html = render(view(null));
    expect(html).toContain('aria-label="발표 대본 (선택) 올리기"');
    expect(html).not.toContain('지우기');
  });
});
