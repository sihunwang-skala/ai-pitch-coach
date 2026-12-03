import { describe, expect, it } from 'vitest';
import { MAX_COACH_QUESTION } from '@/api/coach';
import type { CoachAnswer, CoachSuggestion, ScriptKeyword, ScriptSlide } from '@/types/api';
import {
  NO_SUGGESTION_TEXT,
  caretAfter,
  findPlaceSlideNo,
  isIncluded,
  keywordSentence,
  keywordQuestion,
  suggestionHasKeyword,
  toAdvice,
} from './keywordCheck';

// 장표 글·제목만 다른 장 하나
function slide(slideNo: number, title: string | null, sourceText: string | null): ScriptSlide {
  return {
    slideNo,
    title,
    sourceText,
    imageUrl: null,
    text: '',
    aiDraft: false,
    estimatedSec: 0,
    recommendedSec: null,
    keywordCount: 0,
  };
}

function keyword(text: string): ScriptKeyword {
  return { id: 1, text, slideNos: [], coachingSlideNo: null };
}

function answer(suggestion: CoachSuggestion | null): CoachAnswer {
  return {
    answerable: true,
    answer: '답',
    refs: [],
    unverifiedNumbers: [],
    unverifiedQuotes: [],
    suggestion,
  };
}

const SUGGESTION: CoachSuggestion = {
  slideNo: 7,
  text: '무중단 전환 절차로 업무가 멈추지 않습니다.',
  after: null,
  seconds: 5,
};

describe('isIncluded', () => {
  it('들어 있음은 slideNos로만 셈 — 사전 코칭 장(coachingSlideNo)이 있어도 글이 없으면 빠진 키워드 (백엔드 #378)', () => {
    expect(isIncluded({ ...keyword('전 구간 데이터 암호화'), coachingSlideNo: 11 })).toBe(false);
    expect(isIncluded({ ...keyword('무중단 전환'), slideNos: [7], coachingSlideNo: 7 })).toBe(true);
  });
});

describe('keywordQuestion', () => {
  it('키워드를 넣어 장과 문장을 함께 묻는 질문', () => {
    const question = keywordQuestion(' 무중단 전환 ');
    expect(question).toContain("'무중단 전환' 키워드를 발표 스크립트에 넣고 싶어요");
    expect(question).toContain('그 장에서 그대로 읽을 문장');
  });

  it('아주 긴 키워드는 잘라서 질문 한도(500자)를 넘지 않게', () => {
    const question = keywordQuestion('가'.repeat(600));
    expect(question.length).toBe(MAX_COACH_QUESTION);
    expect(question).toContain('키워드를 발표 스크립트에 넣고 싶어요');
  });
});

describe('toAdvice', () => {
  it('추천 문장이 오면 found', () => {
    expect(toAdvice(3, answer(SUGGESTION))).toEqual({
      keywordId: 3,
      status: 'found',
      suggestion: SUGGESTION,
    });
  });

  it('추천 문장이 없으면 none + 키워드만 넣을 수 있다는 안내', () => {
    expect(toAdvice(3, answer(null))).toEqual({
      keywordId: 3,
      status: 'none',
      message: NO_SUGGESTION_TEXT,
    });
  });
});

describe('suggestionHasKeyword', () => {
  it('공백을 빼고 비교', () => {
    expect(suggestionHasKeyword(SUGGESTION, '무중단전환')).toBe(true);
  });

  it('추천 문장에 키워드가 없으면 false', () => {
    expect(suggestionHasKeyword(SUGGESTION, '24시간 관제')).toBe(false);
  });
});

describe('keywordSentence', () => {
  it('키워드로 틀 문장을 만듦 (앞뒤 공백은 뺌)', () => {
    expect(keywordSentence(' 보안 인증(ISMS-P) ')).toBe(
      '보안 인증(ISMS-P)도 함께 말씀드리겠습니다.',
    );
  });
});

describe('caretAfter', () => {
  it('넣은 문장 바로 뒤', () => {
    expect(caretAfter('앞 문장. 넣은 문장. 뒤 문장.', '넣은 문장.')).toBe(12);
  });

  it('같은 문장이 여러 번이면 마지막 것 뒤', () => {
    expect(caretAfter('가. 가.', '가.')).toBe(5);
  });

  it('못 찾으면 글 끝', () => {
    expect(caretAfter('고친 글', '넣은 문장.')).toBe(4);
  });
});

describe('findPlaceSlideNo', () => {
  const slides = [
    slide(1, '표지', null),
    slide(2, '구축 방식', '3단계 구축\n무중단전환 절차'),
    slide(3, '무중단 전환', null),
  ];

  it('장표 글에 키워드가 있으면 그 장 — 공백은 빼고 비교', () => {
    expect(findPlaceSlideNo(keyword('무중단 전환'), slides, 1)).toBe(2);
  });

  it('장표 글에 없고 제목에 있으면 그 장', () => {
    expect(findPlaceSlideNo(keyword('표지'), slides, 3)).toBe(1);
  });

  it('어느 장에도 없으면 지금 쓰는 장', () => {
    expect(findPlaceSlideNo(keyword('24시간 관제'), slides, 3)).toBe(3);
  });

  it('빈 키워드는 아무 장에도 없는 것으로 봄', () => {
    expect(findPlaceSlideNo(keyword('  '), slides, 2)).toBe(2);
  });
});
