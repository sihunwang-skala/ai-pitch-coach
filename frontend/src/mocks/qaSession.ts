// src/mocks/qaSession.ts — 질의응답 연습의 연습용(가짜) 음성 서버
// 진짜 서버와 같은 순서로 신호를 보냄: 생각 중 → 질문 시작 → AI 말하는 중 → (내 답변) → 답변 확정 → 다음 질문
// START에 warmup이 있으면(첫 연습) 본 질문 전에 연습 질문 3개(마이크 확인 1개 + 일반 질문 2개)를 warmup: true로 먼저 함 (#201)
// 소리는 나지 않음. 본 질문 순서는 일반 → 꼬리 1 → 꼬리 2 → 일반 … 을 되풀이
import type { QaTransport } from '@/lib/qaTransport';
import type { QaCommand, QaServerEvent, QuestionStartedEvent } from '@/types/qa';

const THINK_MS = 800; // 질문을 준비하는 시간
const SPEAK_MS = 2500; // 질문을 읽는 시간
const PARTIAL_MS = 1000; // 말하는 중 받아쓴 글이 오는 간격
// 답변이 이만큼 길어지면 끼어듦 (가짜에서 끼어들기를 보려고 둔 것)
// 진짜 서버(#201)는 답하다 소리가 7초 끊기면 같은 질문을 repeat: true로 다시 읽고, 그 뒤에도 아무 말이 없으면 다음 질문으로 넘어감
const INTERJECT_MS = 20000;
const WARMUP_COUNT = 3; // 연습 질문 수: 마이크 확인 1개 + 일반 질문 2개
const FU_MAX = 3;

type QuestionKind = Pick<QuestionStartedEvent, 'followup' | 'fu_depth' | 'interjection'>;
const NORMAL: QuestionKind = { followup: false, fu_depth: 0, interjection: false };

// 끝낸 연습이 있는지 — 본 질문에 한 번이라도 답하면 true (새로고침하면 처음으로)
// 진짜 백엔드는 끝낸 연습이 없으면 리포트 상태가 NONE이라, 가짜도 그때만 NONE을 줌 → 첫 연습에만 연습 질문이 나옴
let hasPracticed = false;

export function mockGetQaReportStatus(): Promise<string> {
  return Promise.resolve(hasPracticed ? 'READY' : 'NONE');
}
// 되풀이할 질문 순서
const PATTERN: QuestionKind[] = [
  NORMAL,
  { followup: true, fu_depth: 1, interjection: false },
  { followup: true, fu_depth: 2, interjection: false },
];

// warmup: START에 연습 질문을 달라고 보낼지 (lib/qaTransport.ts의 QaTransportOptions)
export function createMockQaTransport({ warmup = false }: { warmup?: boolean } = {}): QaTransport {
  let listener: (event: QaServerEvent) => void = () => undefined;
  const timers = new Set<ReturnType<typeof setTimeout>>();
  let partialTimer: ReturnType<typeof setInterval> | null = null;
  let interjectTimer: ReturnType<typeof setTimeout> | null = null;
  let step = 0; // PATTERN에서 지금 몇 번째인지
  let warmupLeft = 0; // 남은 연습 질문 수 (START에서 정함)
  let isWarmup = false; // 지금 질문이 연습 질문인지
  let hasReportAnswer = false;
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
    isWarmup = false;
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
        warmup: false,
      },
      THINK_MS,
    );
    emit({ type: 'AGENT_SPEAKING', state: 'started' }, THINK_MS);
    emit({ type: 'AGENT_SPEAKING', state: 'done' }, THINK_MS + SPEAK_MS);
  }

  // 연습 질문 하나 (진짜 서버처럼 생각 중 없이 바로 질문, 위원은 business로 옴)
  function askWarmup() {
    isWarmup = true;
    warmupLeft -= 1;
    emit(
      {
        type: 'QUESTION_STARTED',
        text: warmupLeft === WARMUP_COUNT - 1 ? '(마이크 확인)' : '(연습 질문)',
        evaluator: 'business',
        ...NORMAL,
        fu_type: null,
        fu_max: FU_MAX,
        repeat: false,
        warmup: true,
      },
      0,
    );
    emit({ type: 'AGENT_SPEAKING', state: 'started' }, 0);
    emit({ type: 'AGENT_SPEAKING', state: 'done' }, SPEAK_MS);
  }

  function askNext() {
    if (warmupLeft > 0) {
      askWarmup();
      return;
    }
    // 연습 질문이 끝나면 본 질문의 첫 질문부터
    if (isWarmup) {
      ask(PATTERN[0] ?? NORMAL, false);
      return;
    }
    step += 1;
    ask(PATTERN[step % PATTERN.length] ?? NORMAL, false);
  }

  function send(command: QaCommand) {
    if (command === 'START') {
      warmupLeft = warmup ? WARMUP_COUNT : 0;
      if (warmupLeft > 0) askWarmup();
      else ask(PATTERN[0] ?? NORMAL, false);
    }
    if (command === 'START_ANSWER') {
      if (!isWarmup) hasReportAnswer = true;
      let seconds = 0;
      partialTimer = setInterval(() => {
        seconds += 1;
        listener({ type: 'USER_SPEAKING', partial: `(받아쓰는 중 ${seconds}초)` });
      }, PARTIAL_MS);
      // 답변이 너무 길어지면 끼어들고, 끼어든 뒤의 질문을 함 (연습 질문에는 끼어들지 않음)
      if (isWarmup) return;
      interjectTimer = setTimeout(() => {
        stopAnswering();
        listener({ type: 'AGENT_INTERJECTED', kind: 'too_long', reason: '답변이 길어졌어요' });
        ask({ followup: false, fu_depth: 0, interjection: true }, false);
      }, INTERJECT_MS);
    }
    if (command === 'FINISH_ANSWER') {
      stopAnswering();
      if (!isWarmup) hasPracticed = true; // 본 질문에 답함 → 다음부터는 첫 연습이 아님
      emit({ type: 'ANSWER_COMPLETED', text: '(연습용 답변)' }, 300);
      const timer = setTimeout(() => {
        timers.delete(timer);
        askNext();
      }, 300);
      timers.add(timer);
    }
    if (command === 'END_SESSION') {
      if (hasReportAnswer) hasPracticed = true;
      close();
      listener({
        type: 'SESSION_ENDING',
        talk_id: 'mock-talk',
        practice: hasReportAnswer ? 2 : null,
      });
    }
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
