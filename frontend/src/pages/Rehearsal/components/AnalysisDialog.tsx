// pages/Rehearsal/components/AnalysisDialog.tsx — 발표를 끝내거나 영상을 올린 뒤 뜨는 '분석 중' 창 (피그마 v4 '분석 중 (모달)')
// 분석 중: 진행 막대 + 발표 팁 / 실패: 이유와 다시 하기 버튼 / 끝남: 발표 리포트로 이동
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { Loading } from '@/components';
import { paths } from '@/paths';
import { useAttemptStatusQuery, useCancelAttemptMutation } from '@/queries/attempts';
import type { AttemptFailReason } from '@/types/api';
import { toKnownStage } from '../analysisStage';
import { useFakeProgress } from '../useFakeProgress';
import { AnalysisSteps } from './AnalysisSteps';
import shared from '../shared.module.css';
import styles from './AnalysisDialog.module.css';

// 분석을 기다리는 동안 돌아가며 보여 줄 발표 팁
const TIPS = [
  '문장 끝마다 반 박자 쉬어 보세요. 말이 빨라지는 걸 막고, 듣는 사람이 따라올 틈이 생겨요.',
  '숫자를 말한 뒤에는 잠깐 멈춰 보세요. 중요한 숫자일수록 여운이 있어야 기억에 남아요.',
  '슬라이드를 넘기기 전에 청중을 한 번 바라보세요. 화면보다 사람을 볼 때 신뢰가 생겨요.',
];

const TIP_INTERVAL_MS = 4000; // 팁 하나를 보여 주는 시간

const DEFAULT_FAIL_TEXT = '영상을 분석하지 못했어요. 다시 올려 주세요.';

// 실패 이유 → 화면에 보여 줄 문구 (types/api.ts의 AttemptFailReason 설명 참고)
function describeFail(reason: AttemptFailReason | null): string {
  if (reason === 'UPLOAD_INCOMPLETE') return '영상이 끝까지 올라가지 않았어요. 다시 올려 주세요.';
  if (reason === 'VIDEO_URL_EXPIRED')
    return '분석을 기다리는 시간이 길어져서 멈췄어요. 영상을 다시 올려 주세요.';
  if (reason === 'ANALYSIS_FAILED')
    return '영상을 분석하는 중에 문제가 생겼어요. 다시 올리거나 실시간으로 발표해 주세요.';
  return DEFAULT_FAIL_TEXT;
}

interface AnalysisDialogProps {
  proposalId: number;
  attemptId: number;
  videoSec: number | null; // 분석하는 영상의 길이(초). 진행 막대의 기준 시간에 씀
  // stillAnalyzing: 닫는 순간 아직 분석 중이었는지. true면 쓰는 쪽에서 계속 지켜보게 함 → 끝나면 헤더 알림에 뜸 (분석은 서버에서 계속됨)
  onClose: (stillAnalyzing: boolean) => void;
}

export function AnalysisDialog({ proposalId, attemptId, videoSec, onClose }: AnalysisDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const { data, isError } = useAttemptStatusQuery(proposalId, attemptId);
  const percent = useFakeProgress(videoSec);
  const cancel = useCancelAttemptMutation(proposalId);
  const [tipIndex, setTipIndex] = useState(0); // 지금 보여 주는 팁 번호 (0부터)

  // 화면에 나타날 때 창을 엶. showModal()이라서 Esc로 닫히고 포커스가 창 안에 머묾
  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  // 4초마다 다음 팁으로 넘김. 마지막 팁 다음에는 처음으로 돌아감
  useEffect(() => {
    const timer = setInterval(() => {
      setTipIndex((index) => (index + 1) % TIPS.length);
    }, TIP_INTERVAL_MS);
    return () => clearInterval(timer);
  }, []);

  // 분석이 끝나면 발표 리포트로 넘어감 (못 넘어갔을 때를 대비해 아래에 '리포트 보기' 버튼도 둠)
  useEffect(() => {
    if (data?.status === 'DONE') {
      navigate(paths.report(proposalId, attemptId));
    }
  }, [data?.status, proposalId, attemptId, navigate]);

  const status = data?.status;
  // 단계 값이 있으면 단계 줄(동그라미 + 선)을, 없으면(엔진이 아직 안 줌) 시간으로 어림한 막대를 보여 줌
  const stage = toKnownStage(data?.stage);

  function handleClose() {
    // 끝났거나 실패한 게 아니면 아직 분석 중으로 봄 — 창이 뜬 직후 상태를 받기 전에 닫아도 알림이 가게
    const stillAnalyzing = status !== 'DONE' && status !== 'FAILED';
    onClose(stillAnalyzing);
  }

  // 실패한 뒤 다시 하기: 실패한 회차를 지우고 그 화면으로 감 (은주 님 11/20 — 다시 하기는 지우고 새로 만드는 방식)
  // onSuccess가 아니라 onSettled: 지우기가 실패해도 사용자는 다시 할 수 있어야 함
  // 창도 닫음: 영상 올리기 화면에서 '다시 올리기'를 누르면 같은 화면이라 이동만으로는 창이 안 사라짐
  function handleRetry(to: string) {
    cancel.mutate(attemptId, {
      onSettled: () => {
        onClose(false); // 실패한 회차라 더 지켜볼 것이 없음
        navigate(to);
      },
    });
  }
  const prevTipIndex = (tipIndex - 1 + TIPS.length) % TIPS.length; // 방금 지나간 팁

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="analysis-title"
      onClose={handleClose}
    >
      <header className={styles.header}>
        {status === 'FAILED' ? (
          <span className={`${shared.chip} ${shared.bad}`}>분석 실패</span>
        ) : status === 'DONE' ? (
          <span className={`${shared.chip} ${shared.good}`}>분석 완료</span>
        ) : (
          <span className={`${shared.chip} ${shared.info}`}>분석 중</span>
        )}
        <button type="button" className={styles.close} aria-label="닫기" onClick={handleClose}>
          ×
        </button>
      </header>

      {data === undefined ? (
        isError ? (
          <p className={shared.error} role="alert">
            분석 상태를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.
          </p>
        ) : (
          <Loading />
        )
      ) : data.status === 'FAILED' ? (
        <>
          <h2 id="analysis-title" className={styles.title}>
            영상을 분석하지 못했어요
          </h2>
          <p className={shared.text}>{describeFail(data.failReason)}</p>
          <div className={shared.actions}>
            <button
              type="button"
              className={shared.primary}
              disabled={cancel.isPending}
              onClick={() => handleRetry(paths.rehearsalUpload(proposalId))}
            >
              다시 올리기
            </button>
            <button
              type="button"
              className={shared.outline}
              disabled={cancel.isPending}
              onClick={() => handleRetry(paths.rehearsal(proposalId))}
            >
              실시간으로 발표하기
            </button>
          </div>
        </>
      ) : data.status === 'DONE' ? (
        <>
          <h2 id="analysis-title" className={styles.title}>
            {data.attemptNo}회차 분석이 끝났어요
          </h2>
          <div className={shared.actions}>
            <button
              type="button"
              className={shared.primary}
              onClick={() => navigate(paths.report(proposalId, attemptId))}
            >
              리포트 보기
            </button>
          </div>
        </>
      ) : (
        <>
          <h2 id="analysis-title" className={styles.title}>
            {data.attemptNo}회차 영상을 분석하고 있어요
          </h2>
          <p className={shared.text}>끝나면 발표 리포트로 바로 넘어가요.</p>

          {stage !== null ? (
            <AnalysisSteps stage={stage} videoSec={videoSec} />
          ) : (
            <span
              className={styles.bar}
              role="progressbar"
              aria-label="분석 진행 상황"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={percent}
            >
              <span className={styles.barFill} style={{ width: `${percent}%` }} />
            </span>
          )}

          <aside className={styles.tip}>
            <strong className={styles.tipHead}>발표 팁</strong>
            {/* 팁을 모두 같은 자리에 겹쳐 두고 지금 것만 보이게 함 — 앞 팁은 위로 흐려지고 다음 팁이 아래에서 올라옴 */}
            <div className={styles.tipStage} aria-live="polite">
              {TIPS.map((tip, index) => (
                <p
                  key={tip}
                  className={`${styles.tipText} ${
                    index === tipIndex ? styles.tipOn : index === prevTipIndex ? styles.tipPast : ''
                  }`}
                  aria-hidden={index !== tipIndex}
                >
                  {tip}
                </p>
              ))}
            </div>
          </aside>

          <p className={styles.footnote}>
            기다리지 않아도 괜찮아요. 창을 닫고 다른 작업을 하는 동안에도 분석은 이어져요.
          </p>
        </>
      )}

      {/* TODO: 창을 닫은 뒤 발표 리허설에 다시 들어왔을 때, 분석 중인 회차가 있으면 이 창을 다시 띄우기 (분석 중인 회차를 알려 주는 응답이 필요 — 승민 님과 확인) */}
    </dialog>
  );
}
