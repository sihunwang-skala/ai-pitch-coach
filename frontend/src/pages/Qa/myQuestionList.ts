// pages/Qa/myQuestionList.ts — '내가 추가한 질문'을 서버에 보낼 새 목록으로 만드는 계산
// 서버는 목록을 통째로 받음 (PUT …/qa-questions, 본문 { questions: [{ text }] })
// → 하나를 더하거나 고치거나 지울 때마다, 지금 목록에서 '바뀐 뒤의 전체 목록'을 만들어 보냄. id는 보내지 않음
import type { MyQuestion } from '@/types/api';

export const MAX_QUESTIONS = 20; // 서버가 받는 최대 개수 (넘으면 400)
export const MAX_QUESTION_LENGTH = 500; // 질문 하나의 최대 글자 수 (넘으면 400)

type QuestionToSave = { text: string };

// 목록 끝에 질문 하나를 더한 새 목록
export function withAdded(current: MyQuestion[], text: string): QuestionToSave[] {
  const texts = current.map((item) => ({ text: item.text }));
  return [...texts, { text: text }];
}

// id가 같은 질문의 글만 text로 바꾼 새 목록
export function withEdited(current: MyQuestion[], id: number, text: string): QuestionToSave[] {
  return current.map((item) => ({ text: item.id === id ? text : item.text }));
}

// id가 같은 질문을 뺀 새 목록
export function withRemoved(current: MyQuestion[], id: number): QuestionToSave[] {
  return current.filter((item) => item.id !== id).map((item) => ({ text: item.text }));
}
