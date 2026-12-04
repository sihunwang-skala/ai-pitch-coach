// pages/Script/coachingPlanRules.ts — 대본 화면의 장별 사전 코칭 규칙 (W-F6, 작업 명세 C9·F14)
// 장마다 그 장에 들어간 메시지별로 근거·대사·추천 행동을 보여 주고, 사용자가 한 가지를 고르거나 건너뜀
// 미선택·건너뛰기는 점수에 영향 없음. 장 번호는 서버(coaching-plan의 slideNo)를 따르고 추측하지 않음
import type {
  CoachingCandidate,
  CoachingPlanKind,
  CoachingPlanView,
  ScriptKeyword,
} from '@/types/api';

// 12/4 시연은 쉼 한 가지부터 (작업 명세 W6). 다른 행동은 측정이 붙으면 여기에 더함
export const ENABLED_KINDS: CoachingPlanKind[] = ['PAUSE'];

export const KIND_LABEL: Record<CoachingPlanKind, string> = {
  PAUSE: '쉼',
  VOLUME: '목소리 크기',
  PITCH: '높낮이',
  SLOWER: '속도 늦추기',
  GESTURE: '손짓',
};

export interface SlideMessage {
  messageId: string; // 리포트와 같은 'M1' 꼴
  text: string;
}

// 이 장에 띄울 메시지 (스크립트 키워드의 coachingSlideNo 기준, 백엔드 #378) — 이 메시지들만 사전 코칭을 받아 옴
// slideNos(글자 그대로 들어간 장)는 엔진 메시지가 대본에 그대로 없으면 비어서 쓰지 않음. 키워드 확인 칸은 계속 slideNos를 씀
// coachingSlideNo가 없는(undefined) 예전 응답은 예전처럼 slideNos로 — #378보다 화면이 먼저 나가거나 백엔드만 되돌려도
// 보이던 카드가 사라지지 않게 (#380 지원 님 리뷰). null은 서버가 '띄울 장 없음'이라고 정한 것이라 숨김
// 메시지 ID는 백엔드가 실어 준 엔진 고정 ID(keyword.messageId)만 씀. 엔진 W-E1부터 지운 번호를 다시 쓰지 않아서
// 목록 순서로 만들면 다른 메시지의 코칭이 열림 (#330 은주 님). ID가 없는 옛 키워드는 사전 코칭을 보여 주지 않음
export function slideMessages(keywords: ScriptKeyword[], slideNo: number): SlideMessage[] {
  return keywords.flatMap((keyword) => {
    const messageId = keyword.messageId ?? null;
    const onSlide =
      keyword.coachingSlideNo === undefined
        ? keyword.slideNos.includes(slideNo)
        : keyword.coachingSlideNo === slideNo;
    return messageId !== null && onSlide ? [{ messageId, text: keyword.text }] : [];
  });
}

// 보여 줄 후보 — 지금 켠 종류만. 이미 고른 것은 종류와 상관없이 보여 줌
export function visibleCandidates(plan: CoachingPlanView): CoachingCandidate[] {
  return plan.candidates.filter(
    (candidate) => ENABLED_KINDS.includes(candidate.kind) || candidate.kind === plan.selected?.kind,
  );
}

export type PlanState = 'loading' | 'error' | 'hidden' | 'open' | 'selected';

export function planState(
  plan: CoachingPlanView | undefined,
  slideNo: number,
  isError: boolean,
): PlanState {
  if (plan === undefined) return isError ? 'error' : 'loading';
  if (plan.slideNo !== slideNo) return 'hidden';
  if (plan.selected !== null) return 'selected';
  // 추천할 행동이 없으면 그 메시지 칸을 숨김 — '추천할 행동이 없어요'만 덩그러니 뜨던 것 (12/4 QA 8번)
  if (visibleCandidates(plan).length === 0) return 'hidden';
  return 'open';
}
