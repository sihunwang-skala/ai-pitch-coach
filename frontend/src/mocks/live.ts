// 녹화 중 실시간 받아쓰기 개발용 가짜 응답 — 백엔드 POST /api/proposals/{proposalId}/live(…/chunks, …/end)와 같은 모양
// 받아 적는 척 조각마다 조금 기다림 (엔진은 30초 조각에 몇 초 걸림)
import type { LiveWord } from '@/types/api';

const CHUNK_MS_PER_SEC = 100; // 조각 1초당 기다리는 시간
const MOCK_WORDS = ['오늘은', '음', '보안', '인증', '확보', '방안을', '어', '말씀드리겠습니다.'];

let nextLiveId = 1;

export function mockOpenLiveSession(): Promise<string> {
  const liveId = `mock-live-${nextLiveId}`;
  nextLiveId += 1;
  return new Promise((resolve) => setTimeout(() => resolve(liveId), 200));
}

// 조각 길이만큼 0.5초 간격으로 가짜 단어를 돌려줌 (채움말 '음'·'어'가 섞임)
export function mockSendLiveChunk(offset: number, pcm: ArrayBuffer): Promise<LiveWord[]> {
  const sec = pcm.byteLength / 2 / 16000;
  const words: LiveWord[] = [];
  for (let at = 0; at + 0.4 <= sec; at += 0.5) {
    const word = MOCK_WORDS[words.length % MOCK_WORDS.length] ?? '';
    words.push({ word, start: offset + at, end: offset + at + 0.4 });
  }
  return new Promise((resolve) => setTimeout(() => resolve(words), sec * CHUNK_MS_PER_SEC));
}

export function mockEndLiveSession(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 200));
}
