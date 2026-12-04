// pages/Script/insertAll.ts — [빠진 키워드 한 번에 넣기]의 차례 (화면 없이 시험할 수 있게 넣고 묻는 길을 받음)
// - 시작할 때 고정한 제안에만 묻고 저장함. 화면을 떠나거나 제안이 바뀌면(isCancelled) 온 답은 버리고 남은 키워드는 멈춤 (#414 지원 님 1)
// - 묻기 직전마다 최신 스크립트에서 그 키워드가 아직 빠졌는지 다시 봄 — 앞 문장 하나로 여러 키워드가 채워질 수 있어서 (#414 지원 님 3)
import type { CoachAnswer, CoachSuggestion, ScriptKeyword, ScriptView } from '@/types/api';
import {
  isIncluded,
  keywordQuestion,
  pickKeywordInsert,
  type InsertAllResult,
} from './keywordCheck';

export interface InsertAllDeps {
  latest: () => ScriptView; // 지금 들고 있는 최신 스크립트 (넣을 때마다 서버가 돌려준 값으로 바뀜)
  ask: (question: string) => Promise<CoachAnswer>; // 시작한 제안의 코치에게 물음
  insert: (suggestion: CoachSuggestion) => Promise<ScriptView>; // 시작한 제안의 스크립트에 넣고 저장한 값을 돌려줌
  isCancelled: () => boolean;
  currentNo: number; // 추천이 없을 때 틀 문장을 넣을 장을 못 찾으면 쓰는 장
  onProgress?: (done: number, total: number) => void;
}

export interface InsertAllOutcome {
  result: InsertAllResult;
  first: { slideNo: number; text: string; polish: boolean } | null; // 처음 넣은 문장 (그 장을 보여 주려고)
  cancelled: boolean;
}

// 지금 빠진 키워드 (시작할 때의 목록)
export function missingKeywords(view: ScriptView): ScriptKeyword[] {
  return view.keywords.filter((keyword) => !isIncluded(keyword));
}

// 그 키워드가 최신 스크립트에서 아직 빠져 있는지 (지워졌으면 넣지 않음)
function stillMissing(view: ScriptView, keywordId: number): boolean {
  const keyword = view.keywords.find((item) => item.id === keywordId);
  return keyword !== undefined && !isIncluded(keyword);
}

export async function runInsertAll(deps: InsertAllDeps): Promise<InsertAllOutcome> {
  const missing = missingKeywords(deps.latest());
  const result: InsertAllResult = { suggested: 0, template: 0, failed: 0, error: null };
  let first: InsertAllOutcome['first'] = null;
  for (const [index, keyword] of missing.entries()) {
    if (deps.isCancelled()) return { result, first, cancelled: true };
    if (stillMissing(deps.latest(), keyword.id)) {
      // 묻기에 실패해도 틀 문장은 넣음
      const answer: CoachAnswer | null = await deps
        .ask(keywordQuestion(keyword.text))
        .catch(() => null);
      // 답을 기다리는 동안 화면을 떠났거나 다른 제안으로 갔으면 그 답은 버림
      if (deps.isCancelled()) return { result, first, cancelled: true };
      const view = deps.latest();
      // 답을 기다리는 동안 다른 넣기로 채워졌으면 넣지 않음
      if (stillMissing(view, keyword.id)) {
        const { suggestion, polish } = pickKeywordInsert(
          keyword,
          answer,
          view.slides,
          deps.currentNo,
        );
        try {
          await deps.insert(suggestion);
          if (polish) result.template += 1;
          else result.suggested += 1;
          first ??= { slideNo: suggestion.slideNo, text: suggestion.text, polish };
        } catch (cause) {
          result.failed += 1;
          result.error ??= cause instanceof Error ? cause.message : null;
        }
      }
    }
    deps.onProgress?.(index + 1, missing.length);
  }
  return { result, first, cancelled: false };
}
