// src/types/qa.ts — 질의응답 연습(실시간 음성)에서 음성 서버와 주고받는 것
// 음성 담당 답(2026-11-23) 기준. 연결은 WebSocket이고 글은 JSON, 소리는 따로 덩어리(바이너리)로 오감
// 아직 안 정해진 것: START_ANSWER가 있는지, QUESTION_STARTED의 칸 구성 → 정해지면 이 파일을 맞춤

// 서버 → 화면: AI가 질문을 시작함
export interface QuestionStartedEvent {
  type: 'QUESTION_STARTED';
  text: string; // 질문 글 (연습 중에는 화면에 보여 주지 않고 소리로만 들려줌)
  followup: boolean; // 꼬리질문이면 true
  fu_type: string | null; // 꼬리질문 유형 (더 자세히·검증·근거·순서)
  fu_depth: number; // 꼬리질문이 몇 번째인지 (1부터). 꼬리질문이 아니면 0
  fu_max: number; // 꼬리질문을 최대 몇 번까지 잇는지 (지금 3)
  interjection: boolean; // 끼어든 뒤에 하는 질문이면 true
  repeat: boolean; // 같은 질문을 한 번 더 읽는 것이면 true ("다시 말씀해 주세요"라고 했을 때)
  // 지금 묻는 평가위원 (pages/Qa/qaConfig.ts의 key). 우리가 붙인 임시 칸 — 음성 쪽에 요청할 값이라 없을 수 있음
  evaluator?: string;
}

export type QaServerEvent =
  | QuestionStartedEvent
  | { type: 'AGENT_THINKING' } // AI가 다음 질문을 준비하는 중
  // AI가 말하는 중. started → synth_done(목소리를 다 만듦) → done(다 읽음), 중간에 끊기면 interrupted
  // 'done'은 임시로 붙인 이름 — 서버가 끝을 어떤 값으로 알리는지 확인 필요
  | { type: 'AGENT_SPEAKING'; state: 'started' | 'synth_done' | 'done' | 'interrupted' }
  | { type: 'USER_SPEAKING'; partial: string } // 내가 말하는 중. partial = 지금까지 받아쓴 글
  | { type: 'ANSWER_COMPLETED'; text: string; late?: boolean } // 답변 확정. 평가가 늦으면 late: true로 한 번 더 옴
  | { type: 'AGENT_INTERJECTED'; kind: string; reason: string } // 답변 도중 AI가 끼어듦
  | { type: 'ERROR'; message: string };

// 화면 → 서버 명령. START·FINISH_ANSWER는 확정, START_ANSWER는 미정
// END_SESSION은 임시로 붙인 이름 — 음성 담당 답을 받으면 맞춤
// 다시 듣기·건너뛰기 명령은 없음: 건너뛰기는 없애기로 했고, 다시 듣기는 "다시 말씀해 주세요"라고 말하면 음성 쪽이 처리 (11/24)
export type QaCommand = 'START' | 'START_ANSWER' | 'FINISH_ANSWER' | 'END_SESSION';
