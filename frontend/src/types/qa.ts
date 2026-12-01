// src/types/qa.ts — 질의응답 연습(실시간 음성)에서 음성 서버와 주고받는 것
// 형식은 ai/qa-lab/docs/QA_VOICE_PROTOCOL.md (2026-12-01)와 같음. 음성 서버는 이 파일에 있는 신호만 보냄
// 연결은 WebSocket이고 글은 JSON, 소리는 따로 덩어리(바이너리)로 오감 — 실제 연결은 lib/qaVoiceTransport.ts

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
  // 지금 묻는 평가위원 (pages/Qa/qaConfig.ts의 key: security · tech · business · price)
  evaluator?: string;
}

export type QaServerEvent =
  | QuestionStartedEvent
  | { type: 'AGENT_THINKING' } // AI가 다음 질문을 준비하는 중
  // AI가 말하는 중. started → synth_done(목소리를 다 만듦) → done(다 읽음), 중간에 끊기면 interrupted
  // done은 서버가 소리 길이로 계산해 보냄 → 화면은 실제로 다 튼 뒤에 답변 차례로 넘어감 (lib/qaVoiceTransport.ts)
  | { type: 'AGENT_SPEAKING'; state: 'started' | 'synth_done' | 'done' | 'interrupted' }
  | { type: 'USER_SPEAKING'; partial: string } // 내가 말하는 중. partial = 지금까지 받아쓴 글
  | { type: 'ANSWER_COMPLETED'; text: string; late?: boolean } // 답변 확정. 평가가 늦으면 late: true로 한 번 더 옴
  | { type: 'AGENT_INTERJECTED'; kind: string; reason: string } // 답변 도중 AI가 끼어듦
  | { type: 'ERROR'; message: string };

// 화면 → 서버 명령. 실제로는 {"cmd": 명령} JSON으로 감싸 보냄 (START에는 my_questions가 같이 감)
// 이 밖에 연결 직후의 AUTH(접속권)가 있는데 통로가 알아서 보냄
// 다시 듣기·건너뛰기 명령은 없음: 건너뛰기는 없애기로 했고, 다시 듣기는 "다시 말씀해 주세요"라고 말하면 음성 쪽이 처리 (11/24)
export type QaCommand = 'START' | 'START_ANSWER' | 'FINISH_ANSWER' | 'END_SESSION';
