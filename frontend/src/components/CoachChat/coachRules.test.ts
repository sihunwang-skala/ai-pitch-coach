import { describe, expect, it } from 'vitest';
import type { CoachRef } from '@/types/api';
import {
  findLatestDone,
  insertSentence,
  openerQuestion,
  refSourceLabel,
  shouldCloseOnPointerDown,
  typeStep,
} from './coachRules';

describe('insertSentence', () => {
  const slide = '첫 문장입니다. 둘째 문장입니다.';

  it('after가 있으면 그 문장 바로 뒤에 넣음', () => {
    expect(insertSentence(slide, '새 문장입니다.', '첫 문장입니다.')).toBe(
      '첫 문장입니다. 새 문장입니다. 둘째 문장입니다.',
    );
  });

  it('after가 마지막 문장이면 끝에 붙음', () => {
    expect(insertSentence(slide, '새 문장입니다.', '둘째 문장입니다.')).toBe(
      '첫 문장입니다. 둘째 문장입니다. 새 문장입니다.',
    );
  });

  it('after가 null이면 장 끝', () => {
    expect(insertSentence(slide, '새 문장입니다.', null)).toBe(
      '첫 문장입니다. 둘째 문장입니다. 새 문장입니다.',
    );
  });

  it('그 사이 글을 고쳐 after가 없으면 장 끝', () => {
    expect(insertSentence(slide, '새 문장입니다.', '지운 문장입니다.')).toBe(
      '첫 문장입니다. 둘째 문장입니다. 새 문장입니다.',
    );
  });

  it('같은 문장이 두 번이면 처음 것 뒤', () => {
    expect(insertSentence('가. 나. 가.', '다.', '가.')).toBe('가. 다. 나. 가.');
  });

  it('끝의 줄바꿈·공백은 정리하고 붙임', () => {
    expect(insertSentence('끝 문장입니다.\n\n', '새 문장.', null)).toBe('끝 문장입니다. 새 문장.');
    // 앞 글이 문장 끝 부호 없이 끝나면 줄을 바꿔 붙임 — 앞 문장과 한 문장처럼 이어지지 않게 (12/4 인서 님)
    expect(insertSentence('끝 문장입니다', '새 문장.', null)).toBe('끝 문장입니다\n새 문장.');
  });

  it('빈 장이면 문장만', () => {
    expect(insertSentence('', '  새 문장.  ', null)).toBe('새 문장.');
  });

  it('빈 after는 장 끝', () => {
    expect(insertSentence(slide, '새 문장.', '')).toBe('첫 문장입니다. 둘째 문장입니다. 새 문장.');
  });
});

describe('openerQuestion', () => {
  it('메시지 글을 질문에 넣음', () => {
    expect(openerQuestion('보안 인증(ISMS-P)')).toBe("'보안 인증(ISMS-P)' 넣을 문장 추천해 줘");
  });
});

describe('refSourceLabel', () => {
  const ref = (source: CoachRef['source'], page: number | null): CoachRef => ({
    quote: '근거',
    source,
    page,
    startSec: null,
    slide: null,
    slideInAnswer: null,
  });

  it('출처마다 장·쪽', () => {
    expect(refSourceLabel(ref('TRANSCRIPT', 3))).toBeNull();
    expect(refSourceLabel(ref('SCRIPT', 11))).toBe('스크립트 11장');
    expect(refSourceLabel(ref('SLIDES', 4))).toBe('발표 자료 4장');
    expect(refSourceLabel(ref('RFP', 12))).toBe('RFP 12쪽');
    expect(refSourceLabel(ref('PROPOSAL', 3))).toBe('제안서 3쪽');
    expect(refSourceLabel(ref('MESSAGE', null))).toBe('핵심 메시지');
  });

  it('쪽을 모르면 출처만', () => {
    expect(refSourceLabel(ref('RFP', null))).toBe('RFP');
    expect(refSourceLabel(ref('PROPOSAL', null))).toBe('제안서');
  });
});

describe('findLatestDone', () => {
  it('분석이 끝난 회차 가운데 번호가 가장 큰 것', () => {
    const attempts = [
      { attemptId: 1, attemptNo: 1, status: 'DONE' },
      { attemptId: 3, attemptNo: 3, status: 'ANALYZING' },
      { attemptId: 2, attemptNo: 2, status: 'DONE' },
    ];
    expect(findLatestDone(attempts)?.attemptId).toBe(2);
  });

  it('끝난 회차가 없으면 null (리허설 전)', () => {
    expect(findLatestDone([{ attemptNo: 1, status: 'FAILED' }])).toBeNull();
    expect(findLatestDone([])).toBeNull();
  });
});

describe('shouldCloseOnPointerDown', () => {
  // DOM 없이: 누른 곳은 isConnected만, 상자는 contains만 흉내 냄
  const inside = { isConnected: true } as Node;
  const outside = { isConnected: true } as Node;
  const inToast = { isConnected: true } as Node;
  const removed = { isConnected: false } as Node;
  const panel = { contains: (node: Node | null) => node === inside };
  const toast = { contains: (node: Node | null) => node === inToast };

  it('창 밖을 누르면 닫음', () => {
    expect(shouldCloseOnPointerDown(outside, panel)).toBe(true);
    expect(shouldCloseOnPointerDown(outside, panel, [toast, null])).toBe(true);
  });

  it('창 안을 누르면 닫지 않음', () => {
    expect(shouldCloseOnPointerDown(inside, panel)).toBe(false);
  });

  it('창에 딸린 것(안내 등)을 누르면 닫지 않음', () => {
    expect(shouldCloseOnPointerDown(inToast, panel, [toast])).toBe(false);
  });

  it('누른 곳을 모르거나 창이 없으면 닫지 않음', () => {
    expect(shouldCloseOnPointerDown(null, panel)).toBe(false);
    expect(shouldCloseOnPointerDown(outside, null)).toBe(false);
    expect(shouldCloseOnPointerDown(removed, panel)).toBe(false);
  });
});

describe('typeStep', () => {
  it('짧은 답은 한 글자씩', () => {
    expect(typeStep(30)).toBe(1);
  });

  it('긴 답은 정해진 시간 안에 끝나게 여러 글자씩', () => {
    expect(typeStep(250)).toBe(3);
    expect(typeStep(0)).toBe(1);
  });
});
