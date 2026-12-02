// src/mocks/qaSession.ts — 질의응답 연습의 연습용(가짜) 음성 서버
// 진짜 서버와 같은 순서로 신호를 보냄: 생각 중 → 질문 시작 → AI 말하는 중 → (내 답변) → 답변 확정 → 다음 질문
// 첫 질문 앞의 인사말("발표 잘 들었습니다" 같은)은 진짜 서버가 넣을 부분 — 음성 담당과 정해야 함
// 소리는 나지 않음. 질문 순서는 일반 → 꼬리 1 → 꼬리 2 → 일반 … 을 되풀이
import type { QaTransport } from '@/lib/qaTransport';
import type { QaCommand, QaServerEvent, QuestionStartedEvent } from '@/types/qa';

const THINK_MS = 800; // 질문을 준비하는 시간
const SPEAK_MS = 2500; // 질문을 읽는 시간
const GUIDE_MS = 3000; // 첫 질문 전에 목소리로 연습 방법을 안내하는 시간
const PARTIAL_MS = 1000; // 말하는 중 받아쓴 글이 오는 간격
const INTERJECT_MS = 20000; // 답변이 이만큼 길어지면 끼어듦 (진짜는 75초)
const FU_MAX = 3;

type QuestionKind = Pick<QuestionStartedEvent, 'followup' | 'fu_depth' | 'interjection'>;
const NORMAL: QuestionKind = { followup: false, fu_depth: 0, interjection: false };
// 되풀이할 질문 순서
const PATTERN: QuestionKind[] = [
  NORMAL,
  { followup: true, fu_depth: 1, interjection: false },
  { followup: true, fu_depth: 2, interjection: false },
];

export function createMockQaTransport(): QaTransport {
  let listener: (event: QaServerEvent) => void = () => undefined;
  const timers = new Set<ReturnType<typeof setTimeout>>();
  let partialTimer: ReturnType<typeof setInterval> | null = null;
  let interjectTimer: ReturnType<typeof setTimeout> | null = null;
  let step = 0; // PATTERN에서 지금 몇 번째인지
  // 평가위원: 새 질문마다 다음 위원으로, 꼬리질문은 같은 위원이 이어서 물음
  const EVALUATOR_KEYS = ['security', 'tech', 'business', 'price', 'people', 'external'];
  let evaluatorIndex = -1;
  let currentEvaluator = EVALUATOR_KEYS[0];
  function nextEvaluator() {
    evaluatorIndex = (evaluatorIndex + 1) % EVALUATOR_KEYS.length;
    currentEvaluator = EVALUATOR_KEYS[evaluatorIndex];
    return currentEvaluator;
  }

  function emit(event: QaServerEvent, ms: number) {
    const timer = setTimeout(() => {
      timers.delete(timer);
      listener(event);
    }, ms);
    timers.add(timer);
  }

  function stopAnswering() {
    if (partialTimer !== null) clearInterval(partialTimer);
    if (interjectTimer !== null) clearTimeout(interjectTimer);
    partialTimer = null;
    interjectTimer = null;
  }

  // 질문 하나를 함: 생각 중 → 질문 시작 → 읽기 시작 → 다 읽음
  function ask(kind: QuestionKind, repeat: boolean) {
    emit({ type: 'AGENT_THINKING' }, 0);
    emit(
      {
        type: 'QUESTION_STARTED',
        text: '(연습용 질문)',
        evaluator: kind.followup ? currentEvaluator : nextEvaluator(),
        ...kind,
        fu_type: kind.followup ? '더 자세히' : null,
        fu_max: FU_MAX,
        repeat,
      },
      THINK_MS,
    );
    emit({ type: 'AGENT_SPEAKING', state: 'started' }, THINK_MS);
    emit({ type: 'AGENT_SPEAKING', state: 'done' }, THINK_MS + SPEAK_MS);
  }

  function askNext() {
    step += 1;
    ask(PATTERN[step % PATTERN.length] ?? NORMAL, false);
  }

  function send(command: QaCommand) {
    if (command === 'START') {
      // 첫 질문 전에 목소리 안내: 질문 없이 말하기 시작 → 다 말함 → 그 뒤에 첫 질문
      emit({ type: 'AGENT_SPEAKING', state: 'started' }, 0);
      emit({ type: 'AGENT_SPEAKING', state: 'done' }, GUIDE_MS);
      const timer = setTimeout(() => {
        timers.delete(timer);
        ask(PATTERN[0] ?? NORMAL, false);
      }, GUIDE_MS);
      timers.add(timer);
    }
    if (command === 'START_ANSWER') {
      let seconds = 0;
      partialTimer = setInterval(() => {
        seconds += 1;
        listener({ type: 'USER_SPEAKING', partial: `(받아쓰는 중 ${seconds}초)` });
      }, PARTIAL_MS);
      // 답변이 너무 길어지면 끼어들고, 끼어든 뒤의 질문을 함
      interjectTimer = setTimeout(() => {
        stopAnswering();
        listener({ type: 'AGENT_INTERJECTED', kind: 'too_long', reason: '답변이 길어졌어요' });
        ask({ followup: false, fu_depth: 0, interjection: true }, false);
      }, INTERJECT_MS);
    }
    if (command === 'FINISH_ANSWER') {
      stopAnswering();
      emit({ type: 'ANSWER_COMPLETED', text: '(연습용 답변)' }, 300);
      const timer = setTimeout(() => {
        timers.delete(timer);
        askNext();
      }, 300);
      timers.add(timer);
    }
    if (command === 'END_SESSION') close();
  }

  function close() {
    stopAnswering();
    timers.forEach((timer) => clearTimeout(timer));
    timers.clear();
  }

  return {
    onEvent: (next) => {
      listener = next;
    },
    send,
    close,
  };
}
