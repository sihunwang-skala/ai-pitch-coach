// layouts/CoachLauncher.tsx — 화면 오른쪽 아래 'AI 코치' (발표 스크립트 · 실시간 발표 · 질의응답 연습을 뺀 모든 화면)
// 헤더 틀(MainLayout · ProposalLayout)이 한 번만 띄워서, 화면을 옮겨 다녀도 같은 창·대화가 이어짐 (같은 근거 회차일 때)
// 근거 회차: 리포트 화면이 알려 준 회차(useCoachTarget) → 없으면 그 제안에서 마지막으로 분석이 끝난 회차
// 회차가 없으면(리허설 전) 올린 자료만으로 답함 (백엔드 #192)
import { useState, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import { CoachChat } from '@/components/CoachChat/CoachChat';
import { useAttemptsQuery } from '@/queries/attempts';
import { SetCoachTargetContext, type CoachTarget } from './coachTarget';

// 버튼을 그리지 않는 화면
// - 발표 스크립트: 피그마에 버튼이 없음 (오른쪽 칸과 겹침)
// - 실시간 발표 · 질의응답 연습: 녹화·음성 연습 도중이라 숨김 (#182 승민 님 1, 피그마에는 버튼이 있음)
const HIDDEN_SUFFIXES = ['/script', '/rehearsal/live', '/qa/practice'];

// 제안 안 화면: 리포트가 알려 준 회차 → 마지막으로 분석이 끝난 회차 → 없으면 자료만
export function ProposalCoach({
  proposalId,
  children,
}: {
  proposalId: number;
  children: ReactNode;
}) {
  const [target, setTarget] = useState<CoachTarget | null>(null);
  const { pathname } = useLocation();
  const { data: attempts, isPending } = useAttemptsQuery(proposalId);
  // 회차 목록을 받기 전에도 그리지 않음 — 그 사이에 열면 목록이 온 뒤 근거 회차(key)가 바뀌어 창이 닫힘 (#182 승민 님 2)
  // 목록을 못 받으면(isPending false) 자료만으로 답하는 창으로 그림
  const isHidden =
    HIDDEN_SUFFIXES.some((suffix) => pathname.endsWith(suffix)) || (isPending && target === null);

  const latestDone = (attempts ?? [])
    .filter((attempt) => attempt.status === 'DONE')
    .reduce<{ attemptId: number; attemptNo: number } | null>(
      (latest, attempt) =>
        latest === null || attempt.attemptNo > latest.attemptNo ? attempt : latest,
      null,
    );
  const basis = target ?? latestDone;

  return (
    <SetCoachTargetContext.Provider value={setTarget}>
      {children}
      {!isHidden && (
        // 근거 회차가 바뀌면 새 창 (다른 회차의 대화를 이어 붙이지 않게)
        <CoachChat
          key={basis?.attemptId ?? 'materials'}
          proposalId={proposalId}
          attemptId={basis?.attemptId ?? null}
          intro={
            basis === null
              ? '올린 자료를 근거로 답해요. 대화는 저장되지 않아요.'
              : `${basis.attemptNo}회차 리포트를 근거로 답해요. 대화는 저장되지 않아요.`
          }
          placeholder="이 제안에 대해 물어보기"
          canSeek={target?.canSeek ?? false}
          onSeek={target?.onSeek}
        />
      )}
    </SetCoachTargetContext.Provider>
  );
}

// 제안 밖 화면(내 제안): 근거로 삼을 제안이 없어서 잠김
export function MainCoach() {
  return (
    <CoachChat
      proposalId={null}
      attemptId={null}
      intro="제안을 열면 그 제안의 리포트로 물어볼 수 있어요."
      placeholder="이 제안에 대해 물어보기"
    />
  );
}
