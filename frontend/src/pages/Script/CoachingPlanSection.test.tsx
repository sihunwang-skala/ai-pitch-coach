// 대본 화면의 장별 사전 코칭 (W-F6) — 캐시에 넣은 응답으로 그린 글자를 확인
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import { queryKeys } from '@/api/queryKeys';
import type { CoachingPlanView, ScriptKeyword, ScriptSlide } from '@/types/api';
import { CoachingPlanSection } from './components/CoachingPlanSection';

const SLIDE: ScriptSlide = {
  slideNo: 7,
  title: '구축 방식',
  sourceText: null,
  imageUrl: null,
  text: '가장 걱정하시는 부분이 서비스 중단일 텐데요, 저희는 무중단 전환 절차를 적용해 업무가 멈추지 않습니다.',
  aiDraft: false,
  estimatedSec: 20,
  recommendedSec: 50,
  keywordCount: 1,
};

const KEYWORDS: ScriptKeyword[] = [
  { id: 1, text: '보안 인증', slideNos: [], coachingSlideNo: null },
  { id: 2, text: '무중단 전환', slideNos: [7], coachingSlideNo: 7, messageId: 'M2' },
];

const PAUSE = {
  kind: 'PAUSE' as const,
  instruction: '"텐데요" 뒤에서 한 박자 쉬기',
  anchorText: '저희는',
};
const VOLUME = { kind: 'VOLUME' as const, instruction: '크게 말하기', anchorText: '멈추지' };

function render(plan: CoachingPlanView | null) {
  const client = new QueryClient();
  if (plan !== null) client.setQueryData(queryKeys.coachingPlan(1, 'M2'), plan);
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <CoachingPlanSection proposalId={1} slide={SLIDE} keywords={KEYWORDS} />
    </QueryClientProvider>,
  );
}

function plan(partial: Partial<CoachingPlanView>): CoachingPlanView {
  return {
    revision: 'r1',
    slideNo: 7,
    sourceQuote: '무중단 전환 절차를 적용한다 (제안서 4.2)',
    scriptQuote: '저희는 무중단 전환 절차를 적용해 업무가 멈추지 않습니다.',
    candidates: [PAUSE, VOLUME],
    selected: null,
    ...partial,
  };
}

describe('CoachingPlanSection', () => {
  it('안 고른 상태: 근거·후보별 대사와 건너뛰기, 눌리지 않은 버튼', () => {
    const html = render(plan({}));
    expect(html).toContain('“무중단 전환”');
    expect(html).not.toMatch(/>M\d/); // 메시지 ID는 보여 주지 않음
    expect(html).toContain('무중단 전환 절차를 적용한다 (제안서 4.2)');
    expect(html).toContain('내 대사');
    expect(html).toMatch(/<button[^>]*aria-pressed="false"[^>]*>.*적용 · 쉼/);
    expect(html).toMatch(/적용 · 쉼[^<]*<\/span><span[^>]*>내 대사 · 저희는</);
    expect(html).toMatch(/적용 · 목소리 크기[^<]*<\/span><span[^>]*>내 대사 · 멈추지</);
    expect(html).toContain('크게 말하기');
    expect(html).toContain('건너뛰기');
    expect(html).not.toContain('선택 해제');
  });

  it('고른 상태: 눌린 버튼과 선택 해제', () => {
    const html = render(plan({ selected: PAUSE }));
    expect(html).toMatch(/<button[^>]*aria-pressed="true"[^>]*>.*✓ 적용함 · 쉼/);
    expect(html).toContain('선택 해제');
    expect(html).not.toContain('건너뛰기');
  });

  it('후보가 없으면 그 메시지 칸을 숨김 — 다 숨으면 사전 코칭 칸도 없음 (12/4 QA 8번)', () => {
    expect(render(plan({ candidates: [] }))).toBe('');
  });

  it('받는 중이면 찾는 중 표시', () => {
    expect(render(null)).toContain('추천 행동을 찾는 중이에요…');
  });

  it('서버가 다른 장이라고 하면 이 장에는 아무것도 안 그림', () => {
    expect(render(plan({ slideNo: 3 }))).toBe('');
  });
});
