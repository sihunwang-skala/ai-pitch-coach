// src/lib/myQuestions.ts — 질의응답 연습에서 사용자가 직접 추가한 질문 목록 (제안마다 따로)
// 지금은 메모리에만 들고 있어서 새로고침하면 비워짐
// TODO: 서버에 저장하는 API가 생기면 이 파일 안만 바꿈. 연습을 시작할 때 이 목록을 음성 쪽에 넘기는 방법도 미정
import { useSyncExternalStore } from 'react';

export interface MyQuestion {
  id: number;
  text: string;
}

const EMPTY: MyQuestion[] = []; // 질문이 없는 제안은 늘 같은 빈 배열을 돌려줌 (매번 새 배열이면 화면이 끝없이 다시 그려짐)
let byProposal: Record<number, MyQuestion[]> = {};
let nextId = 1;
const listeners = new Set<() => void>();

// 질문마다 붙일 새 번호
function createId(): number {
  const id = nextId;
  nextId += 1;
  return id;
}

function notify() {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getMyQuestions(proposalId: number): MyQuestion[] {
  return byProposal[proposalId] ?? EMPTY;
}

// 한 제안의 목록을 새 목록으로 바꿈. 객체와 배열을 고치지 않고 새로 만들어 넣음 (analysisWatch와 같은 이유)
function setMyQuestions(proposalId: number, next: MyQuestion[]) {
  byProposal = { ...byProposal, [proposalId]: next };
  notify();
}

// 질문 하나를 목록 끝에 더함
export function addMyQuestion(proposalId: number, text: string) {
  const current = getMyQuestions(proposalId);
  setMyQuestions(proposalId, [...current, { id: createId(), text }]);
}

// 질문 하나의 글을 바꿈
export function updateMyQuestion(proposalId: number, id: number, text: string) {
  const next = getMyQuestions(proposalId).map((item) =>
    item.id === id ? { ...item, text } : item,
  );
  setMyQuestions(proposalId, next);
}

// 질문 하나를 지움
export function removeMyQuestion(proposalId: number, id: number) {
  const next = getMyQuestions(proposalId).filter((item) => item.id !== id);
  setMyQuestions(proposalId, next);
}

// 화면에서 쓰는 훅 — 목록이 바뀌면 화면이 다시 그려짐
export function useMyQuestions(proposalId: number): MyQuestion[] {
  return useSyncExternalStore(subscribe, () => getMyQuestions(proposalId));
}
