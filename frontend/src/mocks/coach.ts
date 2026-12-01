// 개발용 가짜 AI 코치 답 — POST …/coach와 같은 모양 (진짜 답은 엔진 LLM이 2~3초에 씀)
import type { CoachAnswer } from '@/types/api';

const DELAY_MS = 800;

export function mockAskCoach(question: string): Promise<CoachAnswer> {
  const answer: CoachAnswer = question.includes('날씨')
    ? {
        answerable: false,
        answer: '이 리포트로는 답할 수 없는 질문이에요. 발표 내용이나 점수에 대해 물어봐 주세요.',
        refs: [],
        unverifiedNumbers: [],
        unverifiedQuotes: [],
      }
    : {
        answerable: true,
        answer:
          '1장 도입부에서 말이 가장 빨랐어요(약 369음절/분). 첫 문장 끝마다 반 박자 쉬면 30% 정도 느려질 거예요. 그다음은 7장 일정 설명이에요.',
        refs: [
          { quote: '안녕하십니까 오늘 발표를 맡은', startSec: 10, slide: 1, slideInAnswer: true },
          { quote: '구축 기간은 6개월입니다', startSec: 418.2, slide: 7, slideInAnswer: false },
        ],
        unverifiedNumbers: ['30%'],
        unverifiedQuotes: [],
      };
  return new Promise((resolve) => setTimeout(() => resolve(answer), DELAY_MS));
}
