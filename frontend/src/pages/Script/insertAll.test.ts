// [빠진 키워드 한 번에 넣기] 차례 — 제안을 바꾸면 멈추는지, 앞 문장으로 채워진 키워드는 다시 묻지 않는지 (#414 지원 님 리뷰)
import { describe, expect, it } from 'vitest';
import type {
  CoachAnswer,
  CoachSuggestion,
  ScriptKeyword,
  ScriptSlide,
  ScriptView,
} from '@/types/api';
import { runInsertAll } from './insertAll';

function slide(slideNo: number, text = ''): ScriptSlide {
  return {
    slideNo,
    title: null,
    sourceText: null,
    imageUrl: null,
    text,
    aiDraft: false,
    estimatedSec: 0,
    recommendedSec: null,
    keywordCount: 0,
  };
}

function keyword(id: number, text: string): ScriptKeyword {
  return { id, text, slideNos: [], coachingSlideNo: null };
}

function answerWith(suggestion: CoachSuggestion | null): CoachAnswer {
  return {
    answerable: true,
    answer: '답',
    refs: [],
    unverifiedNumbers: [],
    unverifiedQuotes: [],
    suggestion,
  };
}

// 서버 하나를 흉내 냄: 넣으면 그 장 글에 붙이고, 키워드가 어느 장에 들어 있는지 다시 셈 (공백 빼고 비교)
function fakeServer(keywords: ScriptKeyword[]) {
  let view: ScriptView = {
    slides: [slide(1), slide(2)],
    slidesKey: 'd1-v1',
    keywords,
    estimatedTotalSec: 0,
    limitSec: null,
    importedFile: null,
  };
  const puts: CoachSuggestion[] = [];
  const compact = (text: string) => text.replace(/\s/g, '');
  return {
    puts,
    latest: () => view,
    insert: (suggestion: CoachSuggestion) => {
      puts.push(suggestion);
      const slides = view.slides.map((item) =>
        item.slideNo === suggestion.slideNo
          ? { ...item, text: `${item.text} ${suggestion.text}`.trim() }
          : item,
      );
      view = {
        ...view,
        slides,
        keywords: view.keywords.map((item) => ({
          ...item,
          slideNos: slides
            .filter((s) => compact(s.text).includes(compact(item.text)))
            .map((s) => s.slideNo),
        })),
      };
      return Promise.resolve(view);
    },
  };
}

describe('빠진 키워드 한 번에 넣기', () => {
  it('첫 답을 기다리는 동안 화면을 떠나거나 제안이 바뀌면 그 답은 버리고 저장하지 않는다', async () => {
    const a = fakeServer([keyword(1, '전환'), keyword(2, '이관')]);
    let cancelled = false;
    let asks = 0;
    const outcome = await runInsertAll({
      latest: a.latest,
      ask: () => {
        asks += 1;
        cancelled = true; // 답이 오기 전에 다른 제안으로 감
        return Promise.resolve(
          answerWith({ slideNo: 1, text: '전환합니다.', after: null, seconds: 1 }),
        );
      },
      insert: a.insert,
      isCancelled: () => cancelled,
      currentNo: 1,
    });
    expect(outcome.cancelled).toBe(true);
    expect(asks).toBe(1);
    expect(a.puts).toHaveLength(0);
  });

  it('앞에서 넣은 문장으로 뒤 키워드가 채워지면 다시 묻지도 넣지도 않는다', async () => {
    const server = fakeServer([keyword(1, '전환'), keyword(2, '이관')]);
    const questions: string[] = [];
    const outcome = await runInsertAll({
      latest: server.latest,
      ask: (question) => {
        questions.push(question);
        return Promise.resolve(
          answerWith({ slideNo: 1, text: '전환과 이관을 함께 합니다.', after: null, seconds: 2 }),
        );
      },
      insert: server.insert,
      isCancelled: () => false,
      currentNo: 1,
    });
    expect(questions).toHaveLength(1);
    expect(server.puts).toHaveLength(1);
    expect(server.latest().slides[0].text).toBe('전환과 이관을 함께 합니다.');
    expect(outcome.result).toEqual({ suggested: 1, template: 0, failed: 0, error: null });
  });

  it('시작할 때 이미 들어 있는 키워드는 묻지 않는다 (저장을 마친 최신 글 기준)', async () => {
    const server = fakeServer([{ ...keyword(1, '전환'), slideNos: [1] }, keyword(2, '이관')]);
    const questions: string[] = [];
    await runInsertAll({
      latest: server.latest,
      ask: (question) => {
        questions.push(question);
        return Promise.resolve(answerWith(null));
      },
      insert: server.insert,
      isCancelled: () => false,
      currentNo: 2,
    });
    expect(questions).toHaveLength(1);
    expect(questions[0]).toContain('이관');
    // 추천이 없으면 틀 문장을 지금 장에
    expect(server.puts[0]).toMatchObject({ slideNo: 2, text: '이관도 함께 말씀드리겠습니다.' });
  });
});
