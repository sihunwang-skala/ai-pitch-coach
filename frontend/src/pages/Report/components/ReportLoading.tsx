// pages/Report/components/ReportLoading.tsx — 분석 중인 회차의 발표 리포트 자리 (피그마 v4 '리포트 · 발표 리포트 (불러오는 중)')
// 맨 위 카드: '리포트 만드는 중' + 작은 단계 줄(✓ 받아쓰기 — ② 지표 확인하는 중 — ③ 리포트 만들기) + 그동안 할 일 버튼
// 그 아래: 리포트 카드들이 들어갈 자리를 회색으로 일렁이게 보여 줌 (영상 다시 보기 · 점수 · 항목별 점수 · 다음 연습 배너)
// 리포트는 엔진에서 몇 분 걸려서, 기다리는 동안 질의응답 연습이나 스크립트 다듬기로 넘어갈 수 있게 함
import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { queryKeys } from '@/api/queryKeys';
import { stopWatching, watchAnalysis } from '@/lib/analysisWatch';
import { isQaLocked } from '@/pages/Qa/qaLock';
import { ANALYSIS_STEPS, getStepState, toKnownStage } from '@/pages/Rehearsal/analysisStage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { useAttemptStatusQuery, useAttemptsQuery } from '@/queries/attempts';
import type { VideoSource } from '@/types/api';
import styles from './ReportLoading.module.css';

interface ReportLoadingProps {
  proposalId: number;
  attemptId: number;
}

export function ReportLoading({ proposalId, attemptId }: ReportLoadingProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  // 회차 상태를 5초마다 물음 (분석 중 창·헤더 알림과 같은 설정 → 같은 회차는 한 번만 물음)
  const { data: status } = useAttemptStatusQuery(proposalId, attemptId);
  const { data: attempts } = useAttemptsQuery(proposalId);
  const stage = toKnownStage(status?.stage); // 업로드 중이거나 아직 단계를 모르면 null → 세 단계 모두 '아직'
  const isFinished = status?.status === 'DONE' || status?.status === 'FAILED';
  const source: VideoSource | null =
    attempts?.find((attempt) => attempt.attemptId === attemptId)?.videoSource ?? null;

  // 끝났거나 실패하면 리포트를 다시 받음 → 끝났으면 리포트가, 실패했으면 서버의 실패 문구가 이 자리에 나옴
  useEffect(() => {
    if (isFinished) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.report(proposalId, attemptId) });
    }
  }, [isFinished, proposalId, attemptId, queryClient]);

  // '다 되면 알림으로 알려 드려요' — 이 화면을 보는 동안은 알림 줄을 빼 두고, 끝나기 전에 떠나면 헤더 알림에 올림
  // (분석 중 창을 닫았을 때와 같은 규칙. 떠나는 순간의 값을 읽으려고 ref에 둠)
  const leaving = useRef({ isFinished, source });
  useEffect(() => {
    leaving.current = { isFinished, source };
  }, [isFinished, source]);
  useEffect(() => {
    stopWatching(attemptId);
    return () => {
      const { isFinished: finished, source: lastSource } = leaving.current;
      // 올린 방식을 아직 모르면 '다시 올리기'로 보냄 (실패 알림의 버튼이 갈 화면)
      if (!finished) watchAnalysis(proposalId, attemptId, lastSource ?? 'UPLOAD');
    };
  }, [proposalId, attemptId]);

  // 분석까지 끝난 회차가 없으면 질의응답 연습은 잠겨 있어서 버튼을 끔 (헤더 메뉴의 자물쇠와 같은 기준)
  const qaLocked = isQaLocked(attempts);

  return (
    <div className={styles.page}>
      <section className={styles.progress} aria-labelledby="report-loading-title">
        <div className={styles.progressTitle}>
          <h2 id="report-loading-title" className={styles.title}>
            리포트 만드는 중
          </h2>
          <p className={styles.sub}>다 되면 알림으로 알려 드려요.</p>
        </div>

        <ol className={styles.steps}>
          {ANALYSIS_STEPS.map((step, index) => {
            const state = stage === null ? 'next' : getStepState(index, stage);
            // 앞 단계에서 이 단계로 오는 선 — 이 단계가 끝났거나 하는 중이면 청록
            const isLineOn = state === 'done' || state === 'now';
            return (
              <li
                key={step.stage}
                className={`${styles.step} ${styles[state]}`}
                aria-current={state === 'now' ? 'step' : undefined}
              >
                {index > 0 && (
                  <span
                    className={`${styles.line} ${isLineOn ? styles.lineOn : ''}`}
                    aria-hidden="true"
                  />
                )}
                <span className={styles.circle} aria-hidden="true">
                  {state === 'done' ? (
                    <svg viewBox="0 0 10 8" className={styles.check}>
                      <path
                        d="M1.2 4.2 3.8 6.6 8.8 1.4"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.6"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  ) : (
                    index + 1
                  )}
                </span>
                <span className={styles.label}>
                  {state === 'now' ? step.nowLabel : step.label}
                  {/* 색을 못 봐도 알 수 있게 글자로도 상태를 알림 (화면에는 안 보임) */}
                  {state === 'done' && <span className={styles.srOnly}> (끝남)</span>}
                </span>
              </li>
            );
          })}
        </ol>

        <div className={styles.actions}>
          <button
            type="button"
            className={shared.outline}
            disabled={qaLocked}
            onClick={() => navigate(paths.qa(proposalId))}
          >
            질의응답 연습하기
          </button>
          <button
            type="button"
            className={shared.outline}
            onClick={() => navigate(paths.script(proposalId))}
          >
            스크립트 다듬기
          </button>
        </div>
      </section>

      <ReportSkeleton />
    </div>
  );
}

// 리포트 카드 자리 — 글 없이 회색 막대만, 빛이 비스듬히 지나가며 일렁임. 화면을 읽어 주는 프로그램에는 숨김
// 리포트를 처음 받는 동안(ReportPage)에도 이것만 따로 씀
export function ReportSkeleton() {
  return (
    <div className={styles.skeleton} aria-hidden="true">
      {/* 영상 다시 보기: 제목 줄 → 왼쪽 영상 + 오른쪽 문제 구간 → 장별 칸 */}
      <div className={styles.card}>
        <div className={styles.cardHead}>
          <span className={`${styles.bone} ${styles.boneTitle}`} />
          <span className={`${styles.bone} ${styles.boneChip}`} />
          <span className={`${styles.bone} ${styles.boneHint}`} />
        </div>
        <div className={styles.videoRow}>
          <span className={`${styles.bone} ${styles.boneVideo}`} />
          <div className={styles.problemList}>
            {[0, 1, 2].map((key) => (
              <div key={key} className={styles.problem}>
                <div className={styles.problemText}>
                  <span className={`${styles.bone} ${styles.boneShort}`} />
                  <span className={`${styles.bone} ${styles.boneLine}`} />
                </div>
                <span className={`${styles.bone} ${styles.boneTag}`} />
              </div>
            ))}
            <span className={`${styles.bone} ${styles.boneBlock}`} />
          </div>
        </div>
        <div className={styles.slideStrip}>
          {Array.from({ length: 12 }, (_, key) => (
            <span key={key} className={`${styles.bone} ${styles.boneSlide}`} />
          ))}
        </div>
      </div>

      {/* 점수: 왼쪽 도넛 카드 + 오른쪽 회차별 점수 그래프 */}
      <div className={styles.scoreRow}>
        <div className={`${styles.card} ${styles.scoreCard}`}>
          <span className={`${styles.bone} ${styles.boneLine}`} />
          <span className={`${styles.bone} ${styles.boneDonut}`} />
          <span className={`${styles.bone} ${styles.boneShort}`} />
        </div>
        <div className={`${styles.card} ${styles.chartCard}`}>
          <span className={`${styles.bone} ${styles.boneTitle}`} />
          <span className={`${styles.bone} ${styles.boneChart}`} />
        </div>
      </div>

      {/* 항목별 점수: 접힌 한 줄 */}
      <div className={`${styles.card} ${styles.itemsCard}`}>
        <span className={`${styles.bone} ${styles.boneTitle}`} />
        {[0, 1, 2, 3, 4].map((key) => (
          <span key={key} className={`${styles.bone} ${styles.boneItem}`} />
        ))}
      </div>

      {/* 다음 연습 배너: 어두운 바탕 위 옅은 막대 */}
      <div className={styles.banner}>
        <div className={styles.bannerText}>
          <span className={`${styles.bone} ${styles.boneOnDark} ${styles.boneShort}`} />
          <span className={`${styles.bone} ${styles.boneOnDark} ${styles.boneLine}`} />
        </div>
        <span className={`${styles.bone} ${styles.boneOnDark} ${styles.boneButton}`} />
      </div>
    </div>
  );
}
