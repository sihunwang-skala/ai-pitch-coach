// pages/Qa/useQaSession.ts — 질의응답 연습 한 번을 맡는 훅 (연결 · 상태 · 버튼이 부를 함수 · 답변 시간)
import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import { createQaTransport, type QaTransport } from '@/lib/qaTransport';
import { INITIAL_QA_STATE, qaReducer } from './qaSession';

export function useQaSession() {
  const [state, dispatch] = useReducer(qaReducer, INITIAL_QA_STATE);
  const transportRef = useRef<QaTransport | null>(null);
  const [answerSec, setAnswerSec] = useState(0); // 이번 답변을 시작한 뒤 걸린 시간(초)

  // 화면을 떠나면 연결을 끊음
  useEffect(() => {
    return () => transportRef.current?.close();
  }, []);

  const isAnswering = state.phase === 'answering';
  useEffect(() => {
    if (!isAnswering) return;
    // 답하는 동안 1초마다 답변 시간을 올림 (0으로 되돌리는 건 begin에서 질문이 끝날 때)
    const timer = setInterval(() => setAnswerSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, [isAnswering]);

  // 질의응답 시작하기: 먼저 5초를 셈 (세는 숫자는 화면이 useCountdown으로 보여 주고, 다 세면 begin을 부름)
  const start = useCallback(() => {
    transportRef.current?.close();
    transportRef.current = null;
    dispatch({ type: 'LOCAL_COUNTDOWN' });
  }, []);

  // 다 센 뒤 진짜 시작: 통로를 만들고, 서버가 보내는 신호를 상태 규칙(qaReducer)에 넘김
  const begin = useCallback(() => {
    const transport = createQaTransport();
    transportRef.current = transport;
    transport.onEvent((event) => {
      // AI가 질문을 다 읽으면 버튼 없이 바로 답변을 받기 시작함: 답변 시간을 0으로 되돌리고 서버에 알림
      // (START_ANSWER가 없어지고 서버가 알아서 듣기 시작하는 쪽으로 정해지면 send 줄만 지우면 됨)
      if (event.type === 'AGENT_SPEAKING' && event.state === 'done') {
        setAnswerSec(0);
        transport.send('START_ANSWER');
      }
      dispatch(event);
    });
    dispatch({ type: 'LOCAL_START' });
    transport.send('START');
  }, []);

  const finishAnswer = useCallback(() => {
    dispatch({ type: 'LOCAL_FINISH_ANSWER' });
    transportRef.current?.send('FINISH_ANSWER');
  }, []);

  const repeatQuestion = useCallback(() => {
    transportRef.current?.send('REPEAT_QUESTION');
  }, []);

  const skipQuestion = useCallback(() => {
    transportRef.current?.send('SKIP_QUESTION');
  }, []);

  const end = useCallback(() => {
    transportRef.current?.send('END_SESSION');
    transportRef.current?.close();
    transportRef.current = null;
    dispatch({ type: 'LOCAL_END' });
  }, []);

  return { state, answerSec, start, begin, finishAnswer, repeatQuestion, skipQuestion, end };
}
