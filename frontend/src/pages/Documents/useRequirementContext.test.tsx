import { useQuery } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, expect, it, vi } from 'vitest';
import { useRequirementContext } from './useRequirementContext';

vi.mock('@tanstack/react-query', () => ({
  useQuery: vi.fn(() => ({ isPending: false, isError: false, data: undefined })),
}));

vi.mock('@/queries/proposals', () => ({
  useProposalQuery: () => ({ data: { presentationStrategy: 'PERSUASIVE' }, isPending: false }),
}));

afterEach(() => vi.unstubAllGlobals());

it('자료 화면은 필수 대본을 판단할 때 현재 발표 자료와 동기화한다', async () => {
  const fetchScript = vi.fn(async () =>
    Response.json({ slides: [{ slideNo: 1, text: '새 발표 자료의 노트' }] }),
  );
  vi.stubGlobal('fetch', fetchScript);

  function Requirements() {
    useRequirementContext(17);
    return null;
  }
  renderToStaticMarkup(<Requirements />);
  const options = vi.mocked(useQuery).mock.calls[0]?.[0];
  expect(options?.queryKey).toEqual(['script', 17]);
  const query = options?.queryFn;
  if (typeof query !== 'function') throw new Error('대본 동기화 쿼리가 없어요');
  await expect(query({} as never)).resolves.toMatchObject({
    slides: [{ text: '새 발표 자료의 노트' }],
  });
  expect(fetchScript).toHaveBeenCalledWith(
    '/api/proposals/17/script/sync',
    expect.objectContaining({ method: 'POST' }),
  );
});
