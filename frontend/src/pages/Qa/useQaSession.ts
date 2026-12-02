// pages/Qa/useQaSession.ts — 질의응답 연습 한 번을 맡는 훅 (연결 · 상태 · 버튼이 부를 함수 · 답변 시간)
import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import { createQaTransport, type QaTransport, type QaTransportOptions } from '@/lib/qaTransport';
import { INITIAL_QA_STATE, qaReducer } from './qaSession';

export function useQaSession(options: QaTransportOptions) {
  const [state, dispatch] = useReducer(qaReducer, INITIAL_QA_STATE);
  const transportRef = useRef<QaTransport | null>(null);
  // 이번 연습에서 질문을 하나라도 받았는지 — 첫 질문 전의 목소리 안내와 질문을 구분함
  const hasQuestionRef = useRef(false);
  // 연습 시작하기를 누를 때 쓸 값 (제안을 바꾸면 바뀜 — 늘 최신 값을 들고 있음)
  const optionsRef = useRef(options);
  useEffect(() => {
    optionsRef.current = options;
  });
  const [answerSec, setAnswerSec] = useState(0); // 이번 답변을 시작한 뒤 걸린 시간(초)
  const [sessionSec, setSessionSec] = useState(0); // 연습을 시작한 뒤(3초를 다 센 뒤) 지난 시간(초)
  // 음성 서버가 첫 신호를 보냈는지. 연결하는 동안(접속권 받기 등 몇 초)에는 연습 시간을 세지 않으려고 둠
  const [isConnected, setIsConnected] = useState(false);
  // 이번 연습에서 답변한 시간을 모두 더한 값(초) — 끝냈을 때 창의 '평균 답변 시간'에 씀
  const [totalAnswerSec, setTotalAnswerSec] = useState(0);

  // 화면을 떠나면 연결을 끊음
  useEffect(() => {
    return () => transportRef.current?.close();
  }, []);

  const isAnswering = state.phase === 'answering';
  useEffect(() => {
    if (!isAnswering) return;
    // 답하는 동안 1초마다 답변 시간을 올림 (0으로 되돌리는 건 begin에서 질문이 끝날 때)
    const timer = setInterval(() => {
      setAnswerSec((value) => value + 1);
      setTotalAnswerSec((value) => value + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [isAnswering]);

  // 연습이 진행되는 동안 (질문 준비 · 질문 · 답변). 첫 질문 전의 목소리 안내(guiding)는 넣지 않음 — 안내하는 동안에는 남은 시간이 줄지 않게
  const isRunning =
    state.phase === 'thinking' || state.phase === 'asking' || state.phase === 'answering';
  useEffect(() => {
    if (!isRunning || !isConnected) return;
    const timer = setInterval(() => setSessionSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, [isRunning, isConnected]);

  // 연습 시작하기: 통로를 만들어 음성 서버에 연결해 두고 3초를 셈 (세는 숫자는 화면이 useCountdown으로 보여 주고, 다 세면 begin을 부름)
  // 버튼을 누른 이때 만들어야 AI 목소리를 틀 수 있음 (브라우저 자동 재생 막기). 서버가 보내는 신호는 상태 규칙(qaReducer)에 넘김
  const start = useCallback(() => {
    transportRef.current?.close();
    const transport = createQaTransport(optionsRef.current);
    transportRef.current = transport;
    setIsConnected(false);
    hasQuestionRef.current = false;
    transport.onEvent((event) => {
      setIsConnected(true);
      // 오류가 오면 통로도 닫음 — 화면만 끝나고 연결이 남으면 마이크 소리가 계속 나갈 수 있음 (승민 님 #80 리뷰)
      if (event.type === 'ERROR') {
        transport.close();
        transportRef.current = null;
      }
      // AI가 질문을 다 읽으면(화면 재생까지 끝나면) 버튼 없이 바로 답변을 받기 시작함: 답변 시간을 0으로 되돌리고 서버에 알림
      if (event.type === 'QUESTION_STARTED') hasQuestionRef.current = true;
      // 첫 질문 전의 목소리 안내가 끝난 것이면 답변을 받지 않음 (질문을 받은 적이 있을 때만)
      if (event.type === 'AGENT_SPEAKING' && event.state === 'done' && hasQuestionRef.current) {
        setAnswerSec(0);
        transport.send('START_ANSWER');
      }
      dispatch(event);
    });
    dispatch({ type: 'LOCAL_COUNTDOWN' });
  }, []);

  // 다 센 뒤 진짜 시작: 첫 질문을 달라고 알림 (연결이 아직이면 통로가 들고 있다가 연결되면 보냄)
  const begin = useCallback(() => {
    setSessionSec(0);
    setTotalAnswerSec(0);
    dispatch({ type: 'LOCAL_START' });
    transportRef.current?.send('START');
  }, []);

  const finishAnswer = useCallback(() => {
    dispatch({ type: 'LOCAL_FINISH_ANSWER' });
    transportRef.current?.send('FINISH_ANSWER');
  }, []);

  const end = useCallback(() => {
    transportRef.current?.send('END_SESSION');
    transportRef.current?.close();
    transportRef.current = null;
    dispatch({ type: 'LOCAL_END' });
  }, []);

  return { state, answerSec, sessionSec, totalAnswerSec, start, begin, finishAnswer, end };
}
