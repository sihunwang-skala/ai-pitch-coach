// pages/Rehearsal/components/AnalysisSteps.tsx — 분석 중 창의 단계 줄 (아이콘이 든 동그라미를 선으로 이음, 피그마 v4 '분석 중 (모달)')
// 끝난 단계: 청록으로 채운 동그라미 + 흰 아이콘 / 지금 단계: 흰 동그라미 + 청록 테두리 + 뒤에서 퍼지는 빛 / 아직인 단계: 옅은 동그라미
import { useEffect, useState } from 'react';
import type { AnalysisStage } from '@/types/api';
import {
  ANALYSIS_STEPS,
  getFailedStepState,
  getLinePercent,
  getStagePercent,
  getStepState,
  type StepIcon,
} from '../analysisStage';
import { getExpectedAnalysisSec } from '../useFakeProgress';
import styles from './AnalysisSteps.module.css';

// 단계 아이콘 — 색은 동그라미의 글자색(currentColor)을 따라가서 상태마다 흰색·청록·회색으로 바뀜
function StepIconShape({ icon }: { icon: StepIcon }) {
  return (
    <svg className={styles.icon} viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      {icon === 'mic' && (
        <>
          <rect x="5.5" y="1" width="5" height="9" rx="2.5" />
          <rect x="7.25" y="10.5" width="1.5" height="3" rx="0.75" />
          <rect x="4.5" y="13.25" width="7" height="1.5" rx="0.75" />
        </>
      )}
      {icon === 'chart' && (
        <>
          <rect x="2" y="8.5" width="3" height="6" rx="1" />
          <rect x="6.5" y="4.5" width="3" height="10" rx="1" />
          <rect x="11" y="1.5" width="3" height="13" rx="1" />
        </>
      )}
      {icon === 'doc' && (
        // 종이 안의 줄 세 개는 구멍으로 뚫어서, 동그라미 바탕색이 비쳐 보임
        <path
          fillRule="evenodd"
          d="M5 1h6a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V3a2 2 0 0 1 2-2Zm.25 3.5v1.5h5.5V4.5Zm0 3v1.5h5.5V7.5Zm0 3v1.5h3.5v-1.5Z"
        />
      )}
    </svg>
  );
}

const FINISH_MS = 700; // 단계가 끝났을 때 선이 끝까지 차는 것을 보여 주는 시간. 그 뒤에 다음 동그라미가 켜짐

interface AnalysisStepsProps {
  stage: AnalysisStage; // 서버가 알려 준 지금 단계
  videoSec: number | null; // 분석하는 영상의 길이(초). 선이 차오르는 빠르기를 정하는 데 씀
}

export function AnalysisSteps({ stage, videoSec }: AnalysisStepsProps) {
  // 화면에 보여 주는 단계. 서버 단계가 바뀌면 바로 따라가지 않고, 선이 끝까지 찬 뒤에 넘어감
  const [shownStage, setShownStage] = useState(stage);
  const [stageElapsedSec, setStageElapsedSec] = useState(0); // 보여 주는 단계에 들어온 뒤 걸린 시간
  const isFinishing = shownStage !== stage; // 서버는 이미 다음 단계 → 지금 선을 끝까지 채우는 중

  // 1초마다 걸린 시간을 올림
  useEffect(() => {
    const timer = setInterval(() => setStageElapsedSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  // 서버 단계가 바뀌면: 선이 끝까지 차기를 기다렸다가 다음 단계로 넘기고, 걸린 시간을 0부터 다시 셈
  // 대기 중(QUEUED)에는 차오르는 선이 없어서 기다리지 않음
  useEffect(() => {
    if (shownStage === stage) return;
    const timer = setTimeout(
      () => {
        setShownStage(stage);
        setStageElapsedSec(0);
      },
      shownStage === 'QUEUED' ? 0 : FINISH_MS,
    );
    return () => clearTimeout(timer);
  }, [shownStage, stage]);

  // 분석 전체에 걸릴 시간을 단계 수로 고르게 나눔 (단계마다 실제로 얼마나 걸리는지는 아직 모름)
  const expectedStageSec = getExpectedAnalysisSec(videoSec) / ANALYSIS_STEPS.length;
  const nowPercent = isFinishing ? 100 : getStagePercent(stageElapsedSec, expectedStageSec);

  return (
    <div className={styles.wrap}>
      <ol className={styles.steps}>
        {ANALYSIS_STEPS.map((step, index) => {
          const state = getStepState(index, shownStage);
          const isLast = index === ANALYSIS_STEPS.length - 1;
          return (
            <li
              key={step.stage}
              className={`${styles.step} ${styles[state]}`}
              aria-current={state === 'now' ? 'step' : undefined}
            >
              <span className={styles.circleBox} aria-hidden="true">
                {/* 지금 단계에서만 보이는, 동그라미 뒤에서 퍼졌다 사라지는 빛 */}
                <span className={styles.halo} />
                <span className={styles.circle}>
                  <StepIconShape icon={step.icon} />
                </span>
              </span>
              {/* 다음 동그라미로 가는 선 (마지막 단계에는 없음) */}
              {!isLast && (
                <span className={styles.line} aria-hidden="true">
                  <span
                    className={`${styles.lineFill} ${isFinishing ? styles.finishing : ''}`}
                    style={{ width: `${getLinePercent(index, shownStage, nowPercent)}%` }}
                  />
                </span>
              )}
              <span className={styles.label}>
                {state === 'now' ? step.nowLabel : step.label}
                {/* 색을 못 봐도 알 수 있게 글자로도 상태를 알림 (화면에는 안 보임) */}
                {state === 'done' && <span className={styles.srOnly}> (끝남)</span>}
              </span>
            </li>
          );
        })}
      </ol>
      {/* 엔진은 한 번에 하나씩 분석해서, 앞 회차가 끝나기를 기다리는 동안에는 단계가 시작되지 않음 */}
      {shownStage === 'QUEUED' && (
        <p className={styles.queued}>앞 회차 분석이 끝나기를 기다리고 있어요.</p>
      )}
    </div>
  );
}

// 분석 실패 창의 단계 줄 (피그마 v3-B '분석 실패 모달') — 멈춘 단계를 빨간 동그라미와 '…에서 멈춤'으로 보여 줌
// 움직임 없이 그대로 멈춘 모양. 멈춘 단계 앞까지만 선이 차 있음
export function FailedSteps({ failedStage }: { failedStage: AnalysisStage }) {
  return (
    <div className={styles.wrap}>
      <ol className={styles.steps}>
        {ANALYSIS_STEPS.map((step, index) => {
          const state = getFailedStepState(index, failedStage);
          const isLast = index === ANALYSIS_STEPS.length - 1;
          return (
            <li
              key={step.stage}
              className={`${styles.step} ${styles[state]}`}
              aria-current={state === 'failed' ? 'step' : undefined}
            >
              <span className={styles.circleBox} aria-hidden="true">
                <span className={styles.circle}>
                  <StepIconShape icon={step.icon} />
                </span>
              </span>
              {!isLast && (
                <span className={styles.line} aria-hidden="true">
                  <span
                    className={styles.lineFill}
                    style={{ width: state === 'done' ? '100%' : '0%' }}
                  />
                </span>
              )}
              <span className={styles.label}>
                {state === 'failed' ? `${step.label}에서 멈춤` : step.label}
                {state === 'done' && <span className={styles.srOnly}> (끝남)</span>}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
