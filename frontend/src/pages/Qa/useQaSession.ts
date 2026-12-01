// pages/Qa/useQaSession.ts — 질의응답 연습 한 번을 맡는 훅 (연결 · 상태 · 버튼이 부를 함수 · 답변 시간)
import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import {
  createQaTransport,
  prepareQaSound,
  releaseQaSound,
  type QaTransport,
} from '@/lib/qaTransport';
import { INITIAL_QA_STATE, qaReducer } from './qaSession';

// proposalId: 접속권과 '내가 추가한 질문'을 받을 제안
export function useQaSession(proposalId: number) {
  const [state, dispatch] = useReducer(qaReducer, INITIAL_QA_STATE);
  const transportRef = useRef<QaTransport | null>(null);
  const [answerSec, setAnswerSec] = useState(0); // 이번 답변을 시작한 뒤 걸린 시간(초)
  const [sessionSec, setSessionSec] = useState(0); // 연습을 시작한 뒤(3초를 다 센 뒤) 지난 시간(초)
  // 이번 연습에서 답변한 시간을 모두 더한 값(초) — 끝냈을 때 창의 '평균 답변 시간'에 씀
  const [totalAnswerSec, setTotalAnswerSec] = useState(0);
  // 음성 서버가 첫 신호를 보냈는지. 연결하는 동안(접속권 받기 등 몇 초)에는 연습 시간을 세지 않으려고 둠
  const [isConnected, setIsConnected] = useState(false);

  // 화면을 떠나면 연결을 끊음. 3초를 세다가 떠났으면 통로가 아직 없어서 켜 둔 소리 장치만 닫음
  useEffect(() => {
    return () => {
      transportRef.current?.close();
      releaseQaSound();
    };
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

  // 연습이 진행되는 동안 (질문 준비 · 질문 · 답변)
  const isRunning =
    state.phase === 'thinking' || state.phase === 'asking' || state.phase === 'answering';
  useEffect(() => {
    if (!isRunning || !isConnected) return;
    const timer = setInterval(() => setSessionSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, [isRunning, isConnected]);

  // 연습 시작하기: 먼저 3초를 셈 (세는 숫자는 화면이 useCountdown으로 보여 주고, 다 세면 begin을 부름)
  const start = useCallback(() => {
    transportRef.current?.close();
    transportRef.current = null;
    prepareQaSound(); // 버튼을 누른 이 순간에 소리 장치를 켜 둠 (3초 뒤에는 브라우저가 막을 수 있음)
    dispatch({ type: 'LOCAL_COUNTDOWN' });
  }, []);

  // 다 센 뒤 진짜 시작: 통로를 만들고, 서버가 보내는 신호를 상태 규칙(qaReducer)에 넘김
  const begin = useCallback(() => {
    const transport = createQaTransport(proposalId);
    transportRef.current = transport;
    setSessionSec(0);
    setTotalAnswerSec(0);
    setIsConnected(false);
    // 연결하다 실패하면(접속권·마이크·서버) 통로는 스스로 정리함 → 이유만 화면에 넘김
    transport.onConnectError((message) => {
      transportRef.current = null;
      dispatch({ type: 'LOCAL_CONNECT_FAILED', message });
    });
    transport.onEvent((event) => {
      setIsConnected(true);
      // 오류가 오면 통로도 닫음 — 화면만 끝나고 연결이 남으면 마이크 소리가 계속 나갈 수 있음 (승민 님 #80 리뷰)
      if (event.type === 'ERROR') {
        transport.close();
        transportRef.current = null;
      }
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
  }, [proposalId]);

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
