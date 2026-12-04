import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router';
import { expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import { RehearsalUploadPage } from './RehearsalUploadPage';

it('저장 후 돌아오면 성공을 알리고, 파일 저장이 완료된 미분석 회차에만 분석 시작을 제공한다', () => {
  const client = new QueryClient();
  const base = { durationSec: 60, videoSource: 'RECORDING', rehearsedAt: null, failReason: null };
  client.setQueryData(queryKeys.attempts(17), [
    { ...base, attemptNo: 1, attemptId: 10, status: 'UPLOADING', savedVideoId: null },
    { ...base, attemptNo: 2, attemptId: 11, status: 'UPLOADING', savedVideoId: 9 },
    { ...base, attemptNo: 3, attemptId: 12, status: 'DONE', savedVideoId: 10 },
  ]);
  const html = renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <MemoryRouter
        initialEntries={[{ pathname: '/proposals/17/upload', state: { savedRecording: true } }]}
      >
        <Routes>
          <Route path="/proposals/:proposalId/upload" element={<RehearsalUploadPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(html).toContain('영상을 저장했어요.');
  expect(html).toContain('올리는 중');
  expect(html).toContain('저장 완료');
  expect(html).toContain('분석 완료');
  expect(html.match(/>외부 AI 분석 시작</g)).toHaveLength(1);
  // 영상 한도는 서버(VideoService.MAX_SIZE_BYTES)와 같은 3GB
  expect(html).toContain('최대 3GB');
});
