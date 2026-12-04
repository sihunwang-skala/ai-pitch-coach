// pages/Script/keywordCheck.ts — '키워드 반영' 카드에 보일 글과 숫자 계산
// 어느 장에 들어 있는지는 서버가 세어서 줌 (ScriptKeyword.slideNos)
import { MAX_COACH_QUESTION } from '@/api/coach';
import type { CoachAnswer, CoachSuggestion, ScriptKeyword, ScriptSlide } from '@/types/api';

// 그 키워드가 한 장에라도 들어 있는지
export function isIncluded(keyword: ScriptKeyword): boolean {
  return keyword.slideNos.length > 0;
}

// 빠진 키워드가 위로 오게 줄 세움 (원래 순서는 그대로 두고 새 배열을 만듦)
export function sortMissingFirst(keywords: ScriptKeyword[]): ScriptKeyword[] {
  return [...keywords].sort((a, b) => Number(isIncluded(a)) - Number(isIncluded(b)));
}

// 키워드 아래 작은 글. 예) '3장 · 14장' / 없으면 '어느 장에도 없어요'
export function getPlaceText(slideNos: number[]): string {
  if (slideNos.length === 0) return '어느 장에도 없어요';
  return slideNos.map((slideNo) => `${slideNo}장`).join(' · ');
}

// 한 장에라도 들어 있는 키워드 수 (제목 오른쪽 '5 / 6'의 5)
export function countIncluded(keywords: ScriptKeyword[]): number {
  return keywords.filter((keyword) => isIncluded(keyword)).length;
}

// ── 넣을 문장 추천 (AI 코치에게 물음) ──

// 코치에게 보낼 질문. 엔진 코치 규칙(coach_chat._SUGGEST_RULE 7번)이 "스크립트에 넣을 말을 묻거나"일 때 suggestion을 채움
// → '스크립트에 넣고 싶다' · '알맞은 장을 골라' · '그 장에서 그대로 읽을 문장'을 같이 써서 장·문장을 함께 받게 함
// 조사(을/를)가 키워드 끝 글자에 따라 달라서 "'…' 키워드를"로 씀. 질문 한도(500자)를 넘으면 키워드를 자름
export function keywordQuestion(keyword: string): string {
  const build = (text: string) =>
    `'${text}' 키워드를 발표 스크립트에 넣고 싶어요. 넣기 가장 알맞은 장을 골라, 이 키워드가 들어간 문장 1~2개를 그 장에서 그대로 읽을 문장으로 추천해 줘.`;
  const text = keyword.trim();
  const room = MAX_COACH_QUESTION - build('').length;
  return build(text.length <= room ? text : text.slice(0, room));
}

// 추천을 못 받았을 때 넣을 틀 문장 — 키워드 글자만 붙이면 앞 문장과 끊겨서 문장으로 넣음 (#257 은주 님 · 승민 님)
// 조사가 '도'라 키워드 끝 글자와 상관없이 맞음. 넣은 뒤 사용자가 발표에 맞게 다듬음
export function keywordSentence(keyword: string): string {
  return `${keyword.trim()}도 함께 말씀드리겠습니다.`;
}

// 넣은 문장 바로 뒤 커서 자리 — 그 장 글에서 넣은 문장을 찾아 끝. 못 찾으면(그 사이 고쳐짐) 글 끝
// 같은 문장이 여러 번 있으면 마지막 것 (장 끝에 넣는 일이 많아서)
export function caretAfter(text: string, sentence: string): number {
  const index = text.lastIndexOf(sentence.trim());
  return index === -1 ? text.length : index + sentence.trim().length;
}

// 추천 문장에 그 키워드가 들어 있는지 — 엔진이 키워드 없는 문장을 줄 때가 있어서, 없으면 넣기 전에 알려 줌
export function suggestionHasKeyword(suggestion: CoachSuggestion, keyword: string): boolean {
  return includesCompact(suggestion.text, keyword);
}

// 공백·줄바꿈을 빼고 비교 (서버 ScriptAssembler.includes와 같은 규칙). 빈 키워드는 없는 것으로 봄
function includesCompact(text: string | null, keyword: string): boolean {
  const compactKeyword = keyword.replace(/\s/g, '');
  return text !== null && compactKeyword !== '' && text.replace(/\s/g, '').includes(compactKeyword);
}

// 추천을 못 받았을 때 키워드 글자만 넣을 장 (화면에서 정함)
// 1) 장표에 적힌 글(sourceText)이나 제목에 그 키워드가 있는 첫 장 (그 장을 말할 때 꺼내기 좋음)
// 2) 없으면 지금 쓰고 있는 장
export function findPlaceSlideNo(
  keyword: ScriptKeyword,
  slides: ScriptSlide[],
  currentNo: number,
): number {
  const found = slides.find(
    (slide) =>
      includesCompact(slide.sourceText, keyword.text) || includesCompact(slide.title, keyword.text),
  );
  return found?.slideNo ?? currentNo;
}

// ── 빠진 키워드 한 번에 넣기 ──

// 키워드 하나에 넣을 문장. answer는 코치 답 (묻기에 실패했으면 null)
// - 추천 문장이 있고 그 문장에 키워드가 들어 있으면 그 문장 (코치가 고른 장 · 앞 문장 뒤)
// - 아니면 틀 문장(keywordSentence)을 findPlaceSlideNo 장 끝에. polish = 넣은 뒤 다듬어야 하는 틀 문장
export function pickKeywordInsert(
  keyword: ScriptKeyword,
  answer: CoachAnswer | null,
  slides: ScriptSlide[],
  currentNo: number,
): { suggestion: CoachSuggestion; polish: boolean } {
  const suggestion = answer?.suggestion ?? null;
  if (suggestion !== null && suggestionHasKeyword(suggestion, keyword.text)) {
    return { suggestion, polish: false };
  }
  return {
    suggestion: {
      slideNo: findPlaceSlideNo(keyword, slides, currentNo),
      text: keywordSentence(keyword.text),
      after: null,
      seconds: 0,
    },
    polish: true,
  };
}

// 한 번에 넣기를 마친 결과
export interface InsertAllResult {
  suggested: number; // 코치 추천 문장으로 넣은 수
  template: number; // 틀 문장으로 넣은 수
  failed: number; // 넣지 못한 수
  error: string | null; // 넣지 못한 첫 이유 (서버 문구)
}

// 끝난 뒤 한 줄. 예) '빠진 키워드 3개를 넣었어요. 1개는 기본 문장이라 다듬어 주세요.'
export function describeInsertAll(result: InsertAllResult): string {
  const inserted = result.suggested + result.template;
  const parts: string[] = [];
  if (inserted > 0) parts.push(`빠진 키워드 ${inserted}개를 넣었어요.`);
  if (result.template > 0) parts.push(`${result.template}개는 기본 문장이라 다듬어 주세요.`);
  if (result.failed > 0) {
    parts.push(
      `${result.failed}개는 넣지 못했어요${result.error === null ? '.' : `: ${result.error}`}`,
    );
  }
  return parts.join(' ');
}
