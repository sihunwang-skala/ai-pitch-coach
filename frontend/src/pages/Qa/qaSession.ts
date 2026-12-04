// pages/Qa/qaSession.ts — 질의응답 연습의 상태와, 신호를 받을 때마다 상태를 바꾸는 규칙
// 화면(QaPage)은 이 상태만 보고 그림. 서버 신호의 뜻은 types/qa.ts 참고
import type { QaReportTarget } from '@/lib/qaReportTarget';
import type { QaServerEvent, QuestionStartedEvent } from '@/types/qa';

// 지금 무엇을 하는 중인지
export type QaPhase =
  | 'idle' // 시작 전
  | 'counting' // 연습 시작하기를 누른 뒤 3초를 세는 중
  | 'thinking' // AI가 질문을 준비하는 중
  | 'asking' // AI가 질문을 읽는 중 (마이크 꺼짐)
  | 'answering' // 내가 답하는 중 (녹음 중) — 질문이 끝나면 버튼 없이 바로 시작됨
  | 'ending' // 마이크를 닫고 서버가 이번 연습의 리포트 번호를 예약하기를 기다림
  | 'ended'; // 연습을 끝냄

// 질문 종류 — 음성 쪽과 같은 색을 씀: 일반(검정) · 꼬리질문(파랑) · 끼어들기(빨강)
export type QuestionKind = 'normal' | 'followup' | 'interjection';

export interface QaState {
  phase: QaPhase;
  // 본 질문 전의 연습 질문(마이크 확인 + 일반 질문 2개) 단계인지 = 안내(guiding) 단계. 첫 연습에만 있음 (#201)
  // 이 동안에도 질문 → 답변은 똑같이 오가지만, 남은 연습 시간이 줄지 않고 질문 수·답변 수·평가위원에 넣지 않음
  warmup: boolean;
  questionNo: number; // 지금이 몇 번째 일반 질문인지 (꼬리질문·끼어들기·다시 듣기는 세지 않음)
  kind: QuestionKind | null; // 지금 질문의 종류. 아직 질문이 없으면 null
  followupDepth: number; // 꼬리질문이 몇 번째인지 (꼬리질문이 아니면 0)
  followupMax: number; // 꼬리질문을 최대 몇 번 잇는지
  evaluator: string | null; // 지금 묻는 평가위원의 key (qaConfig.ts). 서버가 안 알려 주면 null
  answeredCount: number; // 끝낸 답변 수
  interjectionCount: number; // AI가 끼어든 횟수
  error: string | null;
  reportTarget: QaReportTarget | null;
}

export const INITIAL_QA_STATE: QaState = {
  phase: 'idle',
  warmup: false,
  questionNo: 0,
  kind: null,
  followupDepth: 0,
  followupMax: 3,
  evaluator: null,
  answeredCount: 0,
  interjectionCount: 0,
  error: null,
  reportTarget: null,
};

// 화면에서 버튼을 눌러 생기는 일 (서버 신호와 구분하려고 LOCAL_을 붙임)
export type QaLocalAction =
  | { type: 'LOCAL_COUNTDOWN' } // 연습 시작하기를 누름 → 3초 세기
  | { type: 'LOCAL_START'; warmup: boolean } // 다 세고 연습이 시작됨. warmup = START에 연습 질문을 달라고 보냈는지
  | { type: 'LOCAL_FINISH_ANSWER' } // 답변 끝내기
  | { type: 'LOCAL_END_PENDING' }
  | { type: 'LOCAL_END' }; // 본 질문을 받기 전에 끝냄

export type QaAction = QaServerEvent | QaLocalAction;

// 질문 신호를 보고 종류를 정함
export function getQuestionKind(event: QuestionStartedEvent): QuestionKind {
  // 끼어들기를 먼저 확인함 — 끼어든 뒤의 질문은 꼬리질문 표시가 같이 와도 끼어들기로 보여 줌
  if (event.interjection === true) return 'interjection';
  if (event.followup === true) return 'followup';
  return 'normal';
}

// 지금 상태(state)와 방금 일어난 일(action)을 받아 다음 상태를 돌려줌
// 상태를 직접 고치지 않고 { ...state, 바뀐 칸 } 으로 새 상태를 만듦 (analysisWatch의 새 배열과 같은 이유)
export function qaReducer(state: QaState, action: QaAction): QaState {
  switch (action.type) {
    // ── 화면에서 누른 것 ──
    case 'LOCAL_COUNTDOWN':
      return { ...INITIAL_QA_STATE, phase: 'counting' };
    case 'LOCAL_START':
      // 연습 질문을 달라고 했으면 첫 연습 질문이 오기 전부터 안내 단계로 봄 (그동안 남은 시간이 줄지 않게)
      return { ...state, phase: 'thinking', warmup: action.warmup };
    case 'LOCAL_FINISH_ANSWER':
      return { ...state, phase: 'thinking' }; // 다음 질문을 기다림
    case 'LOCAL_END':
      return { ...state, phase: 'ended' };
    case 'LOCAL_END_PENDING':
      return { ...state, phase: 'ending' };
    case 'SESSION_ENDING':
      return {
        ...state,
        phase: 'ended',
        reportTarget:
          action.practice === null ? null : { talkId: action.talk_id, practice: action.practice },
      };

    // ── 서버가 보낸 것 ──
    case 'AGENT_THINKING':
      return { ...state, phase: 'thinking' };

    case 'QUESTION_STARTED': {
      // 연습 질문: 질문 종류·번호·평가위원은 그대로 둠 (아직 본 질문을 받지 않은 것으로 봄)
      if (action.warmup) return { ...state, phase: 'asking', warmup: true };
      // 질문 번호는 일반 질문일 때만 늘림 (꼬리질문·끼어들기·다시 듣기는 같은 질문의 연장)
      const kind = getQuestionKind(action);
      return {
        ...state,
        phase: 'asking',
        warmup: false, // 본 질문이 오면 안내 단계가 끝남 (서버가 연습 질문을 안 보낸 경우도 여기서 끝남)
        kind,
        followupDepth: action.fu_depth,
        followupMax: action.fu_max,
        evaluator: action.evaluator ?? state.evaluator, // 안 알려 주면 직전 위원 그대로
        questionNo: kind === 'normal' && !action.repeat ? state.questionNo + 1 : state.questionNo,
      };
    }

    case 'AGENT_SPEAKING':
      // 질문을 다 읽으면 버튼 없이 바로 답할 차례 (실제 질의응답처럼 곧바로 답해야 함). 연습 질문도 같음
      // 음성 서버는 말하기 전에 늘 QUESTION_STARTED를 먼저 보냄 — 질문 없이 말하는 안내는 없음 (#202 리뷰)
      if (action.state === 'done') return { ...state, phase: 'answering' };
      return state;

    case 'USER_SPEAKING':
      return state; // 받아쓴 글은 연습 중에 보여 주지 않음 (피그마: 글자는 리포트에서)

    case 'ANSWER_COMPLETED':
      // 늦게 온 평가는 같은 답변이 한 번 더 온 것이라 세지 않음. 연습 질문의 답도 채점하지 않아서 세지 않음
      if (action.late === true || state.warmup) return state;
      return { ...state, answeredCount: state.answeredCount + 1 };

    case 'AGENT_INTERJECTED':
      // 녹음을 멈춘 것으로 봄. 바로 뒤에 끼어든 뒤의 질문이 QUESTION_STARTED로 옴
      return {
        ...state,
        phase: 'thinking',
        interjectionCount: state.warmup ? state.interjectionCount : state.interjectionCount + 1,
      };

    case 'ERROR':
      return { ...state, phase: 'ended', error: action.message };
  }
}

// 이번 연습에 연습 질문을 받을지 — 첫 연습(끝낸 연습이 없어 질의응답 리포트 상태가 NONE)일 때만 (#202 리뷰, 시훈 님 제안)
// reportStatus: GET /api/proposals/{proposalId}/qa/report의 status (READY · GRADING · FAILED · NONE)
export function shouldWarmUp(reportStatus: string): boolean {
  return reportStatus === 'NONE';
}

// 본 질문이 오가는 중인지 (질문 준비 · 질문 · 답변). 이때만 남은 연습 시간이 줄고 평가위원 색을 보여 줌
// 연습 질문(안내 단계)은 넣지 않음 — 연습 질문을 하는 동안에는 남은 시간이 줄지 않게
export function isPracticeRunning(state: QaState): boolean {
  if (state.warmup) return false;
  return state.phase === 'thinking' || state.phase === 'asking' || state.phase === 'answering';
}

// 연습이 어떻게 끝났는지 — 끝난 뒤 카드의 제목·문구·버튼을 정함
//  finished: 오류 없이 끝냄 / notStarted: 첫 본 질문을 받기 전에 오류(접속권·마이크·연결, 연습 질문 중 마이크가 계속 안 들림) / interrupted: 본 질문을 받은 뒤 오류
export type QaEnding = 'finished' | 'notStarted' | 'interrupted';

export function getEnding(state: QaState): QaEnding {
  if (state.error === null) return 'finished';
  return state.kind === null ? 'notStarted' : 'interrupted';
}

// 남은 연습 시간(초). totalSec = 정해 둔 연습 시간, elapsedSec = 연습을 시작한 뒤 지난 시간
export function getRemainingSec(totalSec: number, elapsedSec: number): number {
  return Math.max(0, totalSec - elapsedSec);
}

// 남은 시간이 이보다 적으면 남은 시간과 시계를 빨간색으로 (12/4 QA 23번)
export const TIME_WARNING_SEC = 60;

export function isTimeShort(remainingSec: number): boolean {
  return remainingSec < TIME_WARNING_SEC;
}

// 시간이 다 됐을 때 지금 끝낼지 — AI 평가위원이 말하는 중(asking)이면 그 말이 끝날 때까지 기다림 (12/4 QA 20·23번)
// 음성 서버(운영)에는 아직 시간 제한·마무리 말이 없어서 화면이 끝냄. 서버가 마무리하게 되면 이 규칙을 다시 볼 것
export function shouldEndOnTimeUp(state: QaState, isTimeUp: boolean): boolean {
  return isTimeUp && isPracticeRunning(state) && state.phase !== 'asking';
}
