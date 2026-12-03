// src/types/qa.ts — 질의응답 연습(실시간 음성)에서 음성 서버와 주고받는 것
// 연결 형식: ai/qa-lab/docs/QA_VOICE_PROTOCOL.md (시훈 님, 12/1). 연결은 WebSocket이고 글은 JSON, 소리는 따로 덩어리(바이너리)로 오감
// 음성 서버는 이 파일에 있는 신호만 보냄 — 칸을 바꾸면 음성 서버와 같이

// 서버 → 화면: AI가 질문을 시작함
export interface QuestionStartedEvent {
  type: 'QUESTION_STARTED';
  text: string; // 질문 글 (연습 중에는 화면에 보여 주지 않고 소리로만 들려줌)
  followup: boolean; // 꼬리질문이면 true
  fu_type: string | null; // 꼬리질문 유형 (더 자세히·검증·근거·순서)
  fu_depth: number; // 꼬리질문이 몇 번째인지 (1부터). 꼬리질문이 아니면 0
  fu_max: number; // 꼬리질문을 최대 몇 번까지 잇는지 (지금 3)
  interjection: boolean; // 끼어든 뒤에 하는 질문이면 true
  repeat: boolean; // 같은 질문을 한 번 더 읽는 것이면 true ("다시 말씀해 주세요"라고 했을 때, 답하다 소리가 7초 끊겼을 때)
  // 연습 질문(마이크 확인 1개 + 일반 질문 2개)이면 true, 본 질문은 false. 연습 질문은 START에 warmup: true를 보냈을 때만 옴 (#201)
  // 연습 질문의 답은 채점·리포트에 들어가지 않음. 평가위원(business)도 같이 오지만 화면은 쓰지 않음
  warmup: boolean;
  // 지금 묻는 평가위원 (pages/Qa/qaConfig.ts의 key). 음성 서버가 질문 글을 보고 정함
  evaluator?: string;
}

export type QaServerEvent =
  | QuestionStartedEvent
  | { type: 'SESSION_ENDING'; talk_id: string; practice: number | null }
  | { type: 'AGENT_THINKING' } // AI가 다음 질문을 준비하는 중
  // AI가 말하는 중. started → synth_done(목소리를 다 만듦) → done(다 읽음), 중간에 끊기면 interrupted
  // 'done'은 음성 서버가 소리 길이로 계산해 보냄 → 통로(qaVoiceTransport)가 화면 재생이 끝날 때까지 기다렸다 넘김
  | { type: 'AGENT_SPEAKING'; state: 'started' | 'synth_done' | 'done' | 'interrupted' }
  | { type: 'USER_SPEAKING'; partial: string } // 내가 말하는 중. partial = 지금까지 받아쓴 글
  | { type: 'ANSWER_COMPLETED'; text: string; late?: boolean } // 답변 확정. 평가가 늦으면 late: true로 한 번 더 옴
  | { type: 'AGENT_INTERJECTED'; kind: string; reason: string } // 답변 도중 AI가 끼어듦
  | { type: 'ERROR'; message: string };

// 화면 → 서버 명령. 통로가 {"cmd": …} JSON으로 감싸 보냄 (START에는 내가 추가한 질문과, 첫 연습이면 warmup: true를 같이 보냄)
// START_ANSWER = 질문을 다 들은 뒤 답변 녹음 시작, END_SESSION = 연습 끝 (남은 시간이 0이 될 때 포함)
// 다시 듣기·건너뛰기 명령은 없음: 건너뛰기는 없애기로 했고, 다시 듣기는 "다시 말씀해 주세요"라고 말하면 음성 쪽이 처리 (11/24)
export type QaCommand = 'START' | 'START_ANSWER' | 'FINISH_ANSWER' | 'END_SESSION';
