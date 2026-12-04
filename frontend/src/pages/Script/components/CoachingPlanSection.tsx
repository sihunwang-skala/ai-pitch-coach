// pages/Script/components/CoachingPlanSection.tsx — 장별 편집기 안의 사전 코칭 (W-F6, 작업 명세 C9·F14)
// 이 장에 들어간 메시지마다: 근거(원문 인용) · 내 대사 · 추천 행동 → 적용(고르기) / 건너뛰기 / 선택 해제
// 고른 행동은 리허설 회차를 만들 때 서버가 그대로 고정하고, 리포트 첫 화면에서 관측과 같이 보여 줌
// 대본·자료가 바뀌면 판본이 바뀌어 다시 골라야 함 (저장 글이 바뀌면 새로 받음, 옛 판본으로 저장하면 409 → 서버 문구)
import { useEffect, useId, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { queryKeys } from '@/api/queryKeys';
import shared from '@/pages/Rehearsal/shared.module.css';
import { useCoachingPlansQuery, useSaveCoachingPlanMutation } from '@/queries/coachingPlans';
import type { CoachingPlanKind, CoachingPlanView, ScriptKeyword, ScriptSlide } from '@/types/api';
import {
  KIND_LABEL,
  planState,
  slideMessages,
  visibleCandidates,
  type SlideMessage,
} from '../coachingPlanRules';
import styles from './CoachingPlanSection.module.css';

interface CoachingPlanSectionProps {
  proposalId: number;
  slide: ScriptSlide; // 저장된 장 — 글이 바뀌면 사전 코칭을 새로 받음
  keywords: ScriptKeyword[];
}

export function CoachingPlanSection({ proposalId, slide, keywords }: CoachingPlanSectionProps) {
  const titleId = useId();
  const queryClient = useQueryClient();
  const messages = slideMessages(keywords, slide.slideNo);
  const results = useCoachingPlansQuery(
    proposalId,
    messages.map((message) => message.messageId),
  );

  // 저장된 글이 바뀌면(저장·AI로 고치기·초안) 판본이 바뀌었을 수 있어서 새로 받음 (처음 그릴 때는 그냥 받음)
  const savedText = useRef(slide.text);
  useEffect(() => {
    if (savedText.current === slide.text) return;
    savedText.current = slide.text;
    void queryClient.invalidateQueries({ queryKey: queryKeys.coachingPlans(proposalId) });
  }, [queryClient, proposalId, slide.text]);

  const rows = messages
    .map((message, index) => ({
      message,
      plan: results[index]?.data,
      state: planState(results[index]?.data, slide.slideNo, results[index]?.isError ?? false),
    }))
    .filter((row) => row.state !== 'hidden');
  if (rows.length === 0) return null;

  return (
    <section className={styles.section} aria-labelledby={titleId}>
      <h3 id={titleId} className={styles.title}>
        사전 코칭 · 리허설에서 확인할 행동
      </h3>
      <ul className={styles.list}>
        {rows.map(({ message, plan, state }) => (
          <li key={message.messageId} className={styles.item}>
            {/* 메시지 ID(M1)는 보여 주지 않고 메시지 글만 (12/3 인서 님) */}
            <p className={styles.messageHead}>“{message.text}”</p>
            {state === 'loading' && (
              <p className={styles.sub} role="status">
                추천 행동을 찾는 중이에요…
              </p>
            )}
            {state === 'error' && (
              <p className={shared.error} role="alert">
                추천 행동을 불러오지 못했어요.
              </p>
            )}
            {plan !== undefined && state !== 'loading' && state !== 'error' && (
              <PlanBody proposalId={proposalId} message={message} plan={plan} />
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function PlanBody({
  proposalId,
  message,
  plan,
}: {
  proposalId: number;
  message: SlideMessage;
  plan: CoachingPlanView;
}) {
  const save = useSaveCoachingPlanMutation(proposalId);
  const [skipped, setSkipped] = useState(false);
  const candidates = visibleCandidates(plan);

  function choose(kind: CoachingPlanKind | null) {
    setSkipped(false);
    save.mutate({ messageId: message.messageId, body: { revision: plan.revision, kind } });
  }

  return (
    <div className={styles.body}>
      <dl className={styles.quotes}>
        {plan.sourceQuote !== null && (
          <div className={styles.quote}>
            <dt className={styles.label}>근거</dt>
            <dd>{plan.sourceQuote}</dd>
          </div>
        )}
        {candidates.length === 0 && plan.scriptQuote !== null && (
          <div className={styles.quote}>
            <dt className={styles.label}>내 대사</dt>
            <dd>{plan.scriptQuote}</dd>
          </div>
        )}
      </dl>

      {candidates.length === 0 ? (
        <p className={styles.sub}>이 메시지는 추천할 행동이 없어요.</p>
      ) : skipped ? (
        <p className={styles.sub}>
          건너뛰었어요.{' '}
          <button type="button" className={styles.link} onClick={() => setSkipped(false)}>
            다시 보기
          </button>
        </p>
      ) : (
        <>
          <p className={styles.label} id={`${message.messageId}-actions`}>
            추천 행동
          </p>
          <div
            className={styles.actions}
            role="group"
            aria-labelledby={`${message.messageId}-actions`}
          >
            {candidates.map((candidate) => {
              const isSelected = plan.selected?.kind === candidate.kind;
              return (
                <button
                  key={candidate.kind}
                  type="button"
                  className={`${styles.candidate} ${isSelected ? styles.selected : ''}`}
                  aria-pressed={isSelected}
                  disabled={save.isPending}
                  onClick={() => choose(isSelected ? null : candidate.kind)}
                >
                  <span className={styles.kind}>
                    {isSelected ? '✓ 적용함' : '적용'} · {KIND_LABEL[candidate.kind]}
                  </span>
                  <span className={styles.sub}>내 대사 · {candidate.anchorText}</span>
                  <span>{candidate.instruction}</span>
                </button>
              );
            })}
          </div>
          <div className={styles.footer}>
            {plan.selected === null ? (
              <button
                type="button"
                className={styles.link}
                disabled={save.isPending}
                onClick={() => setSkipped(true)}
              >
                건너뛰기
              </button>
            ) : (
              <button
                type="button"
                className={styles.link}
                disabled={save.isPending}
                onClick={() => choose(null)}
              >
                선택 해제
              </button>
            )}
            {save.isPending && (
              <span className={styles.sub} role="status">
                저장하는 중…
              </span>
            )}
          </div>
        </>
      )}
      {save.isError && (
        <p className={shared.error} role="alert">
          {save.error.message}
        </p>
      )}
    </div>
  );
}
