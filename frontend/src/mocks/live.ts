// 녹화 중 실시간 받아쓰기 개발용 가짜 응답 — 백엔드 POST /api/proposals/{proposalId}/live(…/chunks, …/end)와 같은 모양
// 받아 적는 척 조각마다 조금 기다림 (엔진은 30초 조각에 몇 초 걸림)
const CHUNK_MS_PER_SEC = 100; // 조각 1초당 기다리는 시간

let nextLiveId = 1;

export function mockOpenLiveSession(): Promise<string> {
  const liveId = `mock-live-${nextLiveId}`;
  nextLiveId += 1;
  return new Promise((resolve) => setTimeout(() => resolve(liveId), 200));
}

export function mockSendLiveChunk(pcm: ArrayBuffer): Promise<void> {
  const sec = pcm.byteLength / 2 / 16000;
  return new Promise((resolve) => setTimeout(resolve, sec * CHUNK_MS_PER_SEC));
}

export function mockEndLiveSession(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 200));
}
