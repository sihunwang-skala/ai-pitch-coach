// 개발용 가짜 AI 코치 — POST …/coach · GET …/coach/opener와 같은 모양 (진짜 답은 엔진 LLM이 2~3초에 씀)
import type { CoachAnswer, CoachOpener } from '@/types/api';

const DELAY_MS = 800;

function later<T>(value: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), DELAY_MS));
}

// 피그마 'AI 코치 대화창 (열린 모습)'의 예시 (가짜 스크립트 11장 '보안'에 넣을 문장)
const SUGGESTED_SENTENCE =
  '저희는 ISMS-P 인증을 유지하고 있어, 개인정보 처리 구간을 별도 심사 없이 운영할 수 있습니다.';

export function mockAskCoach(question: string): Promise<CoachAnswer> {
  if (question.includes('날씨')) {
    return later({
      answerable: false,
      answer: '이 리포트로는 답할 수 없는 질문이에요. 발표 내용이나 점수에 대해 물어봐 주세요.',
      refs: [],
      unverifiedNumbers: [],
      unverifiedQuotes: [],
      suggestion: null,
    });
  }
  // 넣을 문장을 묻는 질문 (코치 창의 칩 · 스크립트 화면 키워드 반영 카드의 [빠진 키워드 한 번에 넣기])
  if (question.includes('넣을 문장') || question.includes('스크립트에 넣고 싶어요')) {
    return later({
      answerable: true,
      answer: '11장 보안 설명 끝에 인증 이야기를 한 문장 더하면 좋아요.',
      refs: [
        {
          quote: '정보보호 관리체계 인증(ISMS-P) 보유',
          source: 'RFP',
          page: 12,
          startSec: null,
          slide: null,
          slideInAnswer: null,
        },
        {
          quote: '데이터는 전송 구간과 저장 구간 모두 암호화합니다.',
          source: 'SCRIPT',
          page: 11,
          startSec: null,
          slide: 11,
          slideInAnswer: true,
        },
      ],
      unverifiedNumbers: [],
      unverifiedQuotes: [],
      suggestion: {
        slideNo: 11,
        text: SUGGESTED_SENTENCE,
        after: '데이터는 전송 구간과 저장 구간 모두 암호화합니다.',
        seconds: Math.ceil(SUGGESTED_SENTENCE.replace(/\s/g, '').length / 5),
      },
    });
  }
  return later({
    answerable: true,
    answer:
      '1장 도입부에서 말이 가장 빨랐어요(약 369음절/분). 첫 문장 끝마다 반 박자 쉬면 30% 정도 느려질 거예요. 그다음은 7장 일정 설명이에요.',
    refs: [
      {
        quote: '안녕하십니까 오늘 발표를 맡은',
        source: 'TRANSCRIPT',
        page: 1,
        startSec: 10,
        slide: 1,
        slideInAnswer: true,
      },
      {
        quote: '구축 기간은 6개월입니다',
        source: 'TRANSCRIPT',
        page: 7,
        startSec: 418.2,
        slide: 7,
        slideInAnswer: false,
      },
    ],
    unverifiedNumbers: ['30%'],
    unverifiedQuotes: [],
    suggestion: null,
  });
}

// 회차가 없으면(리허설 전) 할 말이 없음 → null (진짜 서버는 204)
export function mockGetCoachOpener(attemptId: number | null): Promise<CoachOpener | null> {
  if (attemptId === null) return later(null);
  return later({
    text: "2회차까지 '보안 인증(ISMS-P)' 메시지를 한 번도 말하지 않았어요",
    messageText: '보안 인증(ISMS-P)',
    missedInARow: 2,
  });
}
