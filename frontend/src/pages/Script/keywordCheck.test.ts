import { describe, expect, it } from 'vitest';
import { MAX_COACH_QUESTION } from '@/api/coach';
import type { CoachAnswer, CoachSuggestion, ScriptKeyword, ScriptSlide } from '@/types/api';
import {
  caretAfter,
  describeInsertAll,
  findPlaceSlideNo,
  isIncluded,
  keywordSentence,
  keywordQuestion,
  pickKeywordInsert,
  suggestionHasKeyword,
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

  it('문장 키워드는 글자를 그대로 두고 앞뒤와 이어지는 말하는 문장을 달라고 함', () => {
    const question = keywordQuestion('지역 주민과 함께 거리를 만든다');
    expect(question).toContain(
      "'지역 주민과 함께 거리를 만든다' 문장을 발표 스크립트에 넣고 싶어요",
    );
    expect(question).toContain('글자는 그대로');
    expect(question).toContain('앞뒤 문장과 자연스럽게 이어지는');
  });

  it('아주 긴 키워드는 잘라서 질문 한도(500자)를 넘지 않게', () => {
    const question = keywordQuestion('가'.repeat(600));
    expect(question.length).toBe(MAX_COACH_QUESTION);
    expect(question).toContain('키워드를 발표 스크립트에 넣고 싶어요');
  });
});

describe('keywordSentence — 키워드 모양에 맞춘 틀 문장 (12/4 인서 님)', () => {
  it('낱말·구는 "…도 함께 말씀드리겠습니다."', () => {
    expect(keywordSentence(' 무중단 전환 ')).toBe('무중단 전환도 함께 말씀드리겠습니다.');
    // '요'로 끝나는 낱말·띄어 쓰지 않은 '~다' 낱말은 문장으로 보지 않음
    expect(keywordSentence('수요')).toBe('수요도 함께 말씀드리겠습니다.');
    expect(keywordSentence('캐나다')).toBe('캐나다도 함께 말씀드리겠습니다.');
  });

  it("'~다'로 끝나는 문장은 '…다는 점도' — '…다도'가 되지 않게", () => {
    expect(keywordSentence('지역 주민과 함께 거리를 만든다')).toBe(
      '지역 주민과 함께 거리를 만든다는 점도 함께 말씀드리겠습니다.',
    );
  });

  it('이미 말하는 문장이면 그 문장 그대로 한 문장', () => {
    expect(keywordSentence('지역 주민과 함께 만듭니다')).toBe('지역 주민과 함께 만듭니다.');
    expect(keywordSentence('함께 만들어요.')).toBe('함께 만들어요.');
  });

  it('끝 부호가 있는 다른 문장은 그 뒤에 이어 말함', () => {
    expect(keywordSentence('거리를 만든다.')).toBe('거리를 만든다. 이 점도 함께 말씀드리겠습니다.');
  });

  it('어느 모양이든 키워드 글자는 그대로 남음 (들어 있는지는 글자 그대로 셈)', () => {
    for (const text of ['무중단 전환', '거리를 만든다', '함께 만듭니다', '거리를 만든다.']) {
      expect(keywordSentence(text).replace(/\s/g, '')).toContain(text.replace(/\s/g, ''));
    }
  });
});

describe('pickKeywordInsert', () => {
  const slides = [slide(1, '표지', null), slide(4, null, '무중단 전환 계획')];

  it('추천 문장에 키워드가 있으면 그 문장 그대로', () => {
    expect(pickKeywordInsert(keyword('무중단 전환'), answer(SUGGESTION), slides, 1)).toEqual({
      suggestion: SUGGESTION,
      polish: false,
    });
  });

  it('추천이 없으면 키워드가 적힌 장 끝에 틀 문장', () => {
    expect(pickKeywordInsert(keyword('무중단 전환'), answer(null), slides, 1)).toEqual({
      suggestion: {
        slideNo: 4,
        text: '무중단 전환도 함께 말씀드리겠습니다.',
        after: null,
        seconds: 0,
      },
      polish: true,
    });
  });

  it('추천 문장에 키워드가 없거나 묻기에 실패하면 틀 문장', () => {
    expect(pickKeywordInsert(keyword('보안 인증'), answer(SUGGESTION), slides, 1).polish).toBe(
      true,
    );
    expect(pickKeywordInsert(keyword('보안 인증'), null, slides, 1).suggestion.slideNo).toBe(1);
  });
});

describe('describeInsertAll', () => {
  it('넣은 수와 다듬을 틀 문장 수', () => {
    expect(describeInsertAll({ suggested: 2, template: 1, failed: 0, error: null })).toBe(
      '빠진 키워드 3개를 넣었어요. 1개는 기본 문장이라 다듬어 주세요.',
    );
  });

  it('넣지 못한 것은 서버 문구와 함께', () => {
    expect(
      describeInsertAll({ suggested: 0, template: 0, failed: 2, error: '저장하지 못했어요' }),
    ).toBe('2개는 넣지 못했어요: 저장하지 못했어요');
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
