// src/api/live.ts — 녹화 중 실시간 받아쓰기 API 함수 (백엔드 #157, 꼬리질문 연동)
// 녹화 시작에 세션을 열고(liveId), 음성 조각을 차례로 보내고, 마지막 조각 응답을 받은 뒤 끝을 알림
// liveId는 분석을 올릴 때 timeline의 live_caption.live_id에 넣음 → 엔진이 녹화 중 받아 적은 단어를 다시 씀
import { api } from '@/api/client';
import { mockEndLiveSession, mockOpenLiveSession, mockSendLiveChunk } from '@/mocks/live';
import type { LiveChunkResponse, LiveWord } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

interface LiveSessionResponse {
  liveId: string;
}

// 녹화 시작: 받아쓰기 세션을 엶
export async function openLiveSession(proposalId: number, requestId: string): Promise<string> {
  if (USE_MOCK) return mockOpenLiveSession();
  const res = await api<LiveSessionResponse>(`/api/proposals/${proposalId}/live`, {
    method: 'POST',
    body: JSON.stringify({ requestId, externalAiConsent: true }),
  });
  return res.liveId;
}

// 음성 조각 하나 (16kHz 모노 PCM16, 0.2~34초). offset = 녹화 시작부터 조각이 시작한 초
// 응답 = 이 조각에서 받아 적은 단어 (실시간 지표의 채움말). 본문이 없으면(예전 백엔드 204) 빈 목록
export async function sendLiveChunk(
  proposalId: number,
  liveId: string,
  offset: number,
  pcm: ArrayBuffer,
): Promise<LiveWord[]> {
  if (USE_MOCK) return mockSendLiveChunk(offset, pcm);
  const res = await api<LiveChunkResponse | undefined>(
    `/api/proposals/${proposalId}/live/${encodeURIComponent(liveId)}/chunks?offset=${offset.toFixed(3)}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: pcm,
    },
  );
  return res?.words ?? [];
}

// 녹화 끝: 마지막 조각 응답을 받은 다음에 부름 (먼저 부르면 늦게 간 조각이 '이미 끝난 세션'으로 버려짐)
// skippedChunks = 보내는 줄이 밀려 보내지 않은 조각 수
export function endLiveSession(
  proposalId: number,
  liveId: string,
  skippedChunks: number,
): Promise<void> {
  if (USE_MOCK) return mockEndLiveSession();
  return api<void>(`/api/proposals/${proposalId}/live/${encodeURIComponent(liveId)}/end`, {
    method: 'POST',
    body: JSON.stringify({ skippedChunks }),
  });
}
