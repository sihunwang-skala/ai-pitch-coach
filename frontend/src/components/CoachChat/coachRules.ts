// components/CoachChat/coachRules.ts — AI 코치 창의 계산만 (화면 없이 테스트)
import type { CoachRef } from '@/types/api';

// 추천 문장을 그 장 글에 넣은 결과
// - after가 지금 글에 있으면 그 문장 바로 뒤 (같은 문장이 여러 번이면 처음 것)
// - after가 null이거나 그 사이 글을 고쳐서 없으면 장 끝 (백엔드 #192와 같은 규칙)
// 넣는 문장 앞에는 띄어쓰기 한 칸. 빈 장이면 문장만
// 장 끝에 붙일 때 앞 글이 문장 끝 부호로 끝나지 않으면 줄을 바꿔 붙임 — 앞 문장과 한 문장처럼 이어지지 않게 (12/4 인서 님)
export function insertSentence(slideText: string, sentence: string, after: string | null): string {
  const text = sentence.trim();
  const index = after === null || after === '' ? -1 : slideText.indexOf(after);
  if (after === null || index === -1) {
    const body = slideText.trimEnd();
    if (body === '') return text;
    return /[.!?。…"'”’)]$/.test(body) ? `${body} ${text}` : `${body}\n${text}`;
  }
  const cut = index + after.length;
  return `${slideText.slice(0, cut)} ${text}${slideText.slice(cut)}`;
}

// 답의 근거로 삼을 회차: 마지막으로 분석이 끝난 회차. 없으면(리허설 전) null → 올린 자료만으로 답함
export function findLatestDone<T extends { attemptNo: number; status: string }>(
  attempts: T[],
): T | null {
  return attempts
    .filter((attempt) => attempt.status === 'DONE')
    .reduce<T | null>(
      (latest, attempt) =>
        latest === null || attempt.attemptNo > latest.attemptNo ? attempt : latest,
      null,
    );
}

// 첫 말 아래 칩의 질문 — 묻기는 대화를 기억하지 않아서 메시지 글을 질문에 넣음
export function openerQuestion(messageText: string): string {
  return `'${messageText}' 넣을 문장 추천해 줘`;
}

// 근거 한 줄의 출처 표시. 전사문은 시각·장으로 따로 보여 줘서 null
export function refSourceLabel(ref: CoachRef): string | null {
  const { source, page } = ref;
  switch (source) {
    case 'TRANSCRIPT':
      return null;
    case 'SCRIPT':
      return page === null ? '스크립트' : `스크립트 ${page}장`;
    case 'SLIDES':
      return page === null ? '발표 자료' : `발표 자료 ${page}장`;
    case 'RFP':
      return page === null ? 'RFP' : `RFP ${page}쪽`;
    case 'PROPOSAL':
      return page === null ? '제안서' : `제안서 ${page}쪽`;
    case 'MESSAGE':
      return '핵심 메시지';
  }
}

// 창 밖을 눌러 닫을지 — 누른 곳이 창 안이거나 창에 딸린 것(keep: 창이 띄운 안내 등) 안이면 닫지 않음
// 누른 곳이 이미 화면에서 빠졌으면(isConnected false) 어디였는지 알 수 없어 닫지 않음
export function shouldCloseOnPointerDown(
  target: Node | null,
  panel: Pick<Node, 'contains'> | null,
  keep: ReadonlyArray<Pick<Node, 'contains'> | null> = [],
): boolean {
  if (target === null || panel === null || !target.isConnected) return false;
  return ![panel, ...keep].some((box) => box !== null && box.contains(target));
}

// ── 답 글을 한 글자씩 써 보이기 (useTypewriter) ──
export const TYPE_TICK_MS = 20; // 한 번 쓰는 간격
const TYPE_TOTAL_MS = 2000; // 긴 답도 이 시간 안에 다 쓰게

// 한 번에 쓸 글자 수 — 짧은 답은 한 글자씩, 긴 답은 TYPE_TOTAL_MS 안에 끝나게 여러 글자씩
export function typeStep(length: number): number {
  return Math.max(1, Math.ceil(length / (TYPE_TOTAL_MS / TYPE_TICK_MS)));
}
