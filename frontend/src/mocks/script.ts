// 발표 스크립트 개발용 가짜 데이터 — GET …/script, PUT …/script/slides/{slideNo}, POST …/rewrite와 같은 모양 (피그마 예시 값)
// 메모리에만 들고 있어서 새로고침하면 처음 값으로 돌아감
import type {
  ScriptImportedFile,
  ScriptImportResult,
  ScriptKeyword,
  ScriptRewriteRequest,
  ScriptRewriteResult,
  ScriptSlide,
  ScriptSlideUpdateRequest,
  ScriptView,
} from '@/types/api';

const KEYWORD_TEXTS = [
  '보안 인증(ISMS-P)',
  'TCO 30% 절감',
  '무중단 전환',
  '24시간 관제',
  '3단계 구축',
  '전담 PM',
  '전 구간 데이터 암호화', // 엔진이 고쳐 쓴 메시지 — 대본(11장)에 글자 그대로는 없음
];

// 엔진이 메시지를 뽑을 때 정한 장 (백엔드 #378의 두 번째 기준). 글이 대본에 그대로 없을 때만 씀
const ENGINE_SLIDE: Record<string, number> = {
  '전 구간 데이터 암호화': 11,
};

// 장 하나 (글 · AI 초안 여부만 다르고 나머지는 글에서 계산)
function slide(slideNo: number, title: string, text: string, aiDraft = true): ScriptSlide {
  return {
    slideNo,
    title,
    sourceText: null,
    imageUrl: null, // 가짜 데이터에는 장표 그림이 없음
    text,
    aiDraft,
    estimatedSec: Math.round(text.length / 6), // 1초에 6글자쯤
    recommendedSec: 50,
    keywordCount: KEYWORD_TEXTS.filter((keyword) => text.includes(keyword)).length,
  };
}

let byProposal: Record<number, ScriptSlide[]> = {
  1: [
    slide(1, '표지', '안녕하십니까. 2026 하반기 신사업 제안 발표를 맡은 발표자입니다.'),
    slide(2, '목차', '오늘은 제안 배경, 구축 방식, 운영 계획, 기대 효과 순서로 말씀드리겠습니다.'),
    slide(
      3,
      '제안 배경',
      '현행 시스템은 유지 비용이 해마다 늘고 있습니다. 저희는 클라우드 전환으로 TCO 30% 절감을 목표로 합니다.',
    ),
    slide(4, '현황 분석', '현재 서버 42대 가운데 31대가 내용 연수를 넘겼습니다.'),
    slide(5, '목표', '이번 사업의 목표는 안정적인 전환과 운영 비용 절감, 두 가지입니다.'),
    slide(6, '추진 전략', '전략은 단계별 이관과 병행 운영입니다.'),
    slide(
      7,
      '구축 방식',
      '구축은 3단계 구축으로 진행합니다. 1단계에서 현행 시스템을 분석하고, 2단계에서 신규 환경을 병행 운영한 뒤, 3단계에서 최종 전환합니다.\n\n가장 걱정하시는 부분이 서비스 중단일 텐데요, 저희는 무중단 전환 절차를 적용해 전환 당일에도 업무가 멈추지 않습니다.\n\n전 과정은 전담 PM이 책임지고 주 단위로 진행 상황을 공유드리겠습니다.',
    ),
    slide(8, '일정', '전체 일정은 6개월이며, 달마다 중간 점검을 합니다.'),
    slide(9, '운영 계획', '전환 뒤에는 24시간 관제로 장애에 바로 대응합니다.'),
    slide(10, '투입 인력', '경력 10년 이상 인력 6명이 상주합니다.'),
    slide(11, '보안', '데이터는 전송 구간과 저장 구간 모두 암호화합니다.'),
    slide(12, '품질 관리', '단계마다 품질 점검표로 산출물을 확인합니다.'),
    slide(13, '위험 관리', '위험 요소는 주 단위로 점검하고 대응 방안을 미리 준비합니다.'),
    slide(14, '기대 효과', '5년 기준 TCO 30% 절감과 장애 시간 단축을 기대합니다.'),
    slide(15, '유사 실적', '최근 3년 동안 비슷한 규모의 전환 사업을 4건 수행했습니다.'),
    slide(16, '교육·이관', '운영 인력을 대상으로 3회 교육을 진행합니다.'),
    slide(17, '사업비', '사업비는 제안요청서 기준 안에서 구성했습니다.'),
    slide(18, '맺음말', '끝까지 책임지고 완수하겠습니다. 감사합니다.'),
  ],
};

// 제안마다 마지막으로 올린 발표 대본 (없으면 null)
let importedByProposal: Record<number, ScriptImportedFile | null> = {};

// 사전 코칭을 띄울 장 — 백엔드 #378과 같은 순서: 글이 들어간 첫 장 → 엔진이 정한 장(지금 대본에 있을 때만) → null
function coachingSlideNo(slides: ScriptSlide[], text: string): number | null {
  const found = slides.find((item) => item.text.includes(text));
  if (found !== undefined) return found.slideNo;
  const engineSlide = ENGINE_SLIDE[text] ?? null;
  return slides.some((item) => item.slideNo === engineSlide) ? engineSlide : null;
}

// 장 목록으로 화면 전체 값을 만듦 (키워드가 들어간 장 · 전체 예상 시간)
function toView(slides: ScriptSlide[], proposalId: number): ScriptView {
  const keywords: ScriptKeyword[] =
    slides.length === 0
      ? []
      : KEYWORD_TEXTS.map((text, index) => ({
          id: index + 1,
          text,
          // 엔진 고정 ID 예시 — 지운 번호를 다시 쓰지 않아 M3이 비어 있음 (첫 키워드는 엔진 ID를 아직 못 받은 옛 키워드)
          messageId: index === 0 ? null : `M${index < 2 ? index + 1 : index + 2}`,
          slideNos: slides.filter((item) => item.text.includes(text)).map((item) => item.slideNo),
          coachingSlideNo: coachingSlideNo(slides, text),
        }));
  return {
    slides,
    keywords,
    slidesKey: slides.length === 0 ? null : 'mock-v1', // 가짜 데이터는 자료가 바뀌지 않음
    estimatedTotalSec: slides.reduce((sum, item) => sum + item.estimatedSec, 0),
    limitSec: 900,
    importedFile: importedByProposal[proposalId] ?? null,
  };
}

function findSlide(proposalId: number, slideNo: number): ScriptSlide | undefined {
  return (byProposal[proposalId] ?? []).find((item) => item.slideNo === slideNo);
}

// 사전 코칭 가짜 데이터(mocks/coachingPlans.ts)가 대본 판본을 알아채려고 그 장의 지금 글을 읽음
export function mockSlideText(proposalId: number, slideNo: number): string | null {
  return findSlide(proposalId, slideNo)?.text ?? null;
}

// 사전 코칭 가짜 데이터가 메시지(M1…)를 장에 잇는 데 씀 — 스크립트 키워드의 coachingSlideNo와 같은 장
export function mockCoachingSlideNo(proposalId: number, text: string): number | null {
  return coachingSlideNo(byProposal[proposalId] ?? [], text);
}

export const MOCK_KEYWORD_TEXTS = KEYWORD_TEXTS;

export function mockGetScript(proposalId: number): Promise<ScriptView> {
  return Promise.resolve(toView(byProposal[proposalId] ?? [], proposalId));
}

// 서버처럼 그 장의 글만 바꾸고(AI 초안 표시는 꺼짐), 화면 전체 값을 다시 돌려줌
export function mockUpdateScriptSlide(
  proposalId: number,
  slideNo: number,
  body: ScriptSlideUpdateRequest,
): Promise<ScriptView> {
  const found = findSlide(proposalId, slideNo);
  if (found === undefined) return Promise.reject(new Error('없는 장이에요.'));

  const saved = slide(slideNo, found.title ?? '', body.text, false);
  const slides = (byProposal[proposalId] ?? []).map((item) =>
    item.slideNo === slideNo ? saved : item,
  );
  byProposal = { ...byProposal, [proposalId]: slides };
  return new Promise((resolve) => setTimeout(() => resolve(toView(slides, proposalId)), 300));
}

// AI가 고친 글을 돌려줌 (저장은 하지 않음). 가짜라서 글을 간단히만 바꿈
export function mockRewriteScriptSlide(
  proposalId: number,
  slideNo: number,
  body: ScriptRewriteRequest,
): Promise<ScriptRewriteResult> {
  const found = findSlide(proposalId, slideNo);
  if (found === undefined) return Promise.reject(new Error('없는 장이에요.'));

  // 빈 장의 '다시 쓰기'는 서버처럼 장표 글로 새로 씀 (AI 초안 만들기)
  let text =
    found.text.trim() === ''
      ? `${found.title ?? `${slideNo}장`}에 대해 말씀드리겠습니다. (장표를 읽고 쓴 초안 예시)`
      : `${found.text}\n\n(다시 쓴 글 예시)`;
  if (body.mode === 'SHORTER') text = found.text.split('\n\n')[0];
  if (body.mode === 'TONE')
    text = found.text.replaceAll('합니다', '해요').replaceAll('습니다', '어요');
  // 서버처럼 '더 짧게'가 지금 글의 85%보다 길면 거의 안 줄었다고 표시. 가짜 글은 5000자를 넘지 않아 잘리지 않음
  const barelyShortened = body.mode === 'SHORTER' && text.length > found.text.length * 0.85;
  const rewritten = {
    ...slide(slideNo, found.title ?? '', text),
    truncated: false,
    barelyShortened,
  };
  return new Promise((resolve) => setTimeout(() => resolve(rewritten), 600));
}

// 대본 올리기 흉내 — 글을 문단마다 차례대로 장에 넣음 (서버의 '장 표시 없음' 경우만)
export async function mockImportScript(
  proposalId: number,
  file: File,
): Promise<ScriptImportResult> {
  const slides = byProposal[proposalId] ?? [];
  if (slides.length === 0) throw new Error('발표 자료(PPT·PDF)를 먼저 올려 주세요.');
  const blocks = (await file.text())
    .split(/\n\s*\n/)
    .map((block) => block.trim())
    .filter((block) => block !== '');
  const filled = slides.map((item, index) =>
    index < blocks.length ? slide(item.slideNo, item.title ?? '', blocks[index], false) : item,
  );
  byProposal = { ...byProposal, [proposalId]: filled };
  importedByProposal = {
    ...importedByProposal,
    [proposalId]: { fileName: file.name, importedAt: new Date().toISOString().slice(0, 19) },
  };
  return {
    slideCount: slides.length,
    filledCount: Math.min(blocks.length, slides.length),
    splitBy: 'ORDER',
    ignoredSlideNos: [],
    truncatedCount: 0,
  };
}

// 대본 지우기 흉내 — 서버처럼 기록을 지우고 모든 장의 글을 비움
export function mockDeleteScriptImport(proposalId: number): Promise<void> {
  const slides = (byProposal[proposalId] ?? []).map((item) =>
    slide(item.slideNo, item.title ?? '', '', false),
  );
  byProposal = { ...byProposal, [proposalId]: slides };
  importedByProposal = { ...importedByProposal, [proposalId]: null };
  return Promise.resolve();
}
