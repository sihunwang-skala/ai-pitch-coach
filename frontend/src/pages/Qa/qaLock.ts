// pages/Qa/qaLock.ts — 질의응답 연습이 잠겨 있는지 (발표 리허설을 한 번도 안 했으면 잠김)
// 12/3 인서 님: 리포트를 만드는 중(분석 중)에도 열림 — 분석 중엔 실시간 발표의 받아쓰기나 발표 대본으로 질문을 만듦 (백엔드 QaTicketService)
// 발표 내용이 있어야 그 내용으로 질문을 만들 수 있어서, 끝낸 발표가 없을 때는 연습을 막고 안내 화면을 보여 줌
// 제안 상세의 latestAttemptId가 아니라 회차 목록으로 판단함 (승민 님 #101 리뷰)
//  - 백엔드가 latestAttemptId에 아직 늘 null을 넣어서, 그걸로 보면 모든 제안이 잠김
//  - '끝내면 열려요'라는 안내와 뜻이 맞음: 올리는 중이거나 실패한 회차는 세지 않음
//  - 첫 분석이 끝나면 회차 목록을 새로 받으므로(queries/attempts.ts) 새로고침 없이 바로 풀림
import type { AttemptSummary } from '@/types/api';

// attempts: 회차 목록. 아직 받는 중이거나 못 받았으면 undefined → 잠기지 않은 것으로 봄 (메뉴의 자물쇠가 잠깐 번쩍이지 않게)
// 분석이 끝났거나 분석 중인 회차가 하나도 없으면 잠김 (올리는 중·실패한 회차는 세지 않음)
export function isQaLocked(attempts: AttemptSummary[] | undefined): boolean {
  if (attempts === undefined) return false;
  return !attempts.some((attempt) => attempt.status === 'DONE' || attempt.status === 'ANALYZING');
}

// 잠긴 메뉴를 눌렀을 때 화면 아래에 잠깐 뜨는 안내 (잠김 화면으로 넘어가지 않음)
export const QA_LOCKED_TOAST = '발표 리허설을 1번 한 뒤에 질의응답 연습을 할 수 있어요';
