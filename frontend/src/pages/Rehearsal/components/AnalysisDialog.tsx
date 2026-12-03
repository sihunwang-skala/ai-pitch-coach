// pages/Rehearsal/components/AnalysisDialog.tsx — 발표를 끝내거나 영상을 올린 뒤 뜨는 '분석 중' 창 (피그마 v4 '분석 중 (모달)')
// 분석 중: 단계 줄 + 이용 팁 / 실패: 멈춘 단계와 이유, 다시 하기 버튼 (피그마 v3-B '분석 실패 모달') / 끝남: 발표 리포트로 이동
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import { isQaLocked } from '@/pages/Qa/qaLock';
import {
  useAttemptStatusQuery,
  useAttemptsQuery,
  useCancelAttemptMutation,
} from '@/queries/attempts';
import skeleton from '@/styles/skeleton.module.css';
import type { AnalysisStage, VideoSource } from '@/types/api';
import { formatDuration } from '@/utils/duration';
import { getFailedStage, toKnownStage } from '../analysisStage';
import { describeFail } from '../attemptHistory';
import { useFakeProgress } from '../useFakeProgress';
import { AnalysisSteps, FailedSteps } from './AnalysisSteps';
import { getAnalysisTips, type QaAccess } from './analysisTips';
import shared from '../shared.module.css';
import styles from './AnalysisDialog.module.css';

const TIP_INTERVAL_MS = 4000; // 팁 하나를 보여 주는 시간

interface AnalysisDialogProps {
  proposalId: number;
  attemptId: number;
  videoSec: number | null; // 분석하는 영상의 길이(초). 진행 막대의 기준 시간에 씀
  source: VideoSource; // 올린 영상인지 실시간 발표인지 — 실패 문구가 달라짐 (describeFail)
  // stillAnalyzing: 닫는 순간 아직 분석 중이었는지. true면 쓰는 쪽에서 계속 지켜보게 함 → 끝나면 헤더 알림에 뜸 (분석은 서버에서 계속됨)
  onClose: (stillAnalyzing: boolean) => void;
}

export function AnalysisDialog({
  proposalId,
  attemptId,
  videoSec,
  source,
  onClose,
}: AnalysisDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const { data, isError } = useAttemptStatusQuery(proposalId, attemptId);
  const percent = useFakeProgress(videoSec);
  const cancel = useCancelAttemptMutation(proposalId);
  // 맨 처음 팁은 질의응답을 열 수 있는지에 따라 다름 — 회차 목록을 받기 전에는 모르니 빼 둠 (받으면 맨 앞에 들어옴)
  const attemptsQuery = useAttemptsQuery(proposalId);
  const attempts = attemptsQuery.data;
  const qaAccess: QaAccess =
    attempts === undefined ? 'unknown' : isQaLocked(attempts) ? 'locked' : 'open';
  const tips = getAnalysisTips(qaAccess);
  const [tipTick, setTipTick] = useState(0); // 4초마다 1씩 늘어남
  const tipIndex = tipTick % tips.length; // 지금 보여 주는 팁 번호 (0부터). 팁 수가 바뀌어도 범위 안
  // 단계 값이 있으면 단계 줄(동그라미 + 선)을, 없으면(엔진이 아직 안 줌) 시간으로 어림한 막대를 보여 줌
  const stage = toKnownStage(data?.stage);
  // 분석 중에 마지막으로 본 단계 — 실패하면 서버가 단계를 비워 줘서, 어디서 멈췄는지는 이 값으로 보여 줌
  const [lastStage, setLastStage] = useState<AnalysisStage | null>(null);
  if (stage !== null && stage !== lastStage) setLastStage(stage);

  // 화면에 나타날 때 창을 엶. showModal()이라서 Esc로 닫히고 포커스가 창 안에 머묾
  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  // 4초마다 다음 팁으로 넘김. 마지막 팁 다음에는 처음으로 돌아감
  // 팁이 화면에 보이고(분석 중) 맨 처음 팁이 정해진 뒤에야 셈 — 그 전에 넘어가 버리면 맨 처음 팁을 건너뜀
  // 회차 목록을 못 받았으면(isError) 맨 처음 팁 없이 그냥 돌림
  const isTipShown = data !== undefined && data.status !== 'DONE' && data.status !== 'FAILED';
  const isTipReady = isTipShown && (qaAccess !== 'unknown' || attemptsQuery.isError);
  useEffect(() => {
    if (!isTipReady) return;
    const timer = setInterval(() => {
      setTipTick((tick) => tick + 1);
    }, TIP_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [isTipReady]);

  // 분석이 끝나면 발표 리포트로 넘어감 (못 넘어갔을 때를 대비해 아래에 '리포트 보기' 버튼도 둠)
  useEffect(() => {
    if (data?.status === 'DONE') {
      navigate(paths.report(proposalId, attemptId));
    }
  }, [data?.status, proposalId, attemptId, navigate]);

  const status = data?.status;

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
  // 실패 창에서 제안 홈으로: 실패한 회차는 '지난 리허설'에 남겨 두고 창만 닫고 감 (× 닫기와 같음)
  function handleGoHome() {
    onClose(false);
    navigate(paths.home(proposalId));
  }

  const prevTipIndex = (tipIndex - 1 + tips.length) % tips.length; // 방금 지나간 팁
  const isRecorded = source === 'RECORDING'; // 실시간 발표로 녹화한 회차 — 실패 창의 버튼과 영상 이름이 달라짐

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
          <AnalysisSkeleton />
        )
      ) : data.status === 'FAILED' ? (
        <FailedBody
          attemptNo={data.attemptNo}
          failText={describeFail(data.failReason, source)}
          failedStage={getFailedStage(lastStage, data.failReason)}
          videoSec={videoSec}
          isRecorded={isRecorded}
          isBusy={cancel.isPending}
          onRecord={() => handleRetry(paths.rehearsal(proposalId))}
          onUpload={() => handleRetry(paths.rehearsalUpload(proposalId))}
          onHome={handleGoHome}
        />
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

          {/* 이용 팁: 왼쪽 전구 칸 + 오른쪽 글 (왼쪽 정렬) */}
          <aside className={styles.tip}>
            <span className={styles.tipIcon} aria-hidden="true">
              <svg viewBox="0 0 16 16" fill="currentColor">
                <circle cx="8" cy="5.5" r="5" />
                <rect x="5.5" y="8.5" width="5" height="3.5" rx="0.5" />
                <rect x="5.5" y="13" width="5" height="1.6" rx="0.8" />
              </svg>
            </span>
            <div className={styles.tipBody}>
              <strong className={styles.tipHead}>이용 팁</strong>
              {/* 팁을 모두 같은 자리에 겹쳐 두고 지금 것만 보이게 함 — 앞 팁은 위로 흐려지고 다음 팁이 아래에서 올라옴 */}
              <div className={styles.tipStage} aria-live="polite">
                {tips.map((tip, index) => (
                  <p
                    key={tip.id}
                    className={`${styles.tipText} ${
                      index === tipIndex
                        ? styles.tipOn
                        : index === prevTipIndex
                          ? styles.tipPast
                          : ''
                    }`}
                    aria-hidden={index !== tipIndex}
                  >
                    {/* 문장마다 새 줄에서 시작 (창이 좁으면 문장 안에서도 줄이 바뀜) */}
                    {tip.lines.map((line, lineIndex) => (
                      <span key={lineIndex} className={styles.tipLine}>
                        {line}
                      </span>
                    ))}
                  </p>
                ))}
              </div>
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

interface FailedBodyProps {
  attemptNo: number;
  failText: string; // 무슨 일이 있었는지 + 어떻게 하면 되는지 (describeFail)
  failedStage: AnalysisStage | null; // 멈춘 단계. 모르면 null → 단계 줄을 숨김
  videoSec: number | null;
  isRecorded: boolean; // 실시간 발표로 녹화한 회차인지
  isBusy: boolean; // 실패한 회차를 지우는 중 → 버튼을 끔
  onRecord: () => void; // 장치 확인부터 다시 녹화
  onUpload: () => void; // 영상 파일 올리기
  onHome: () => void;
}

// 분석 실패 창의 본문 (피그마 v3-B '분석 실패 모달')
// 녹화한 회차면 '다시 녹화하기'를, 파일로 올린 회차면 '다시 올리기'를 앞(진한 버튼)에 둠
function FailedBody({
  attemptNo,
  failText,
  failedStage,
  videoSec,
  isRecorded,
  isBusy,
  onRecord,
  onUpload,
  onHome,
}: FailedBodyProps) {
  const videoName = isRecorded ? '녹화한 영상' : '올린 영상';
  const videoLength = videoSec === null ? '' : ` · ${formatDuration(Math.round(videoSec))}`;
  const recordButton = (
    <button
      key="record"
      type="button"
      className={isRecorded ? shared.primary : shared.outline}
      disabled={isBusy}
      onClick={onRecord}
    >
      {isRecorded ? '다시 녹화하기' : '실시간으로 발표하기'}
    </button>
  );
  const uploadButton = (
    <button
      key="upload"
      type="button"
      className={isRecorded ? shared.outline : shared.primary}
      disabled={isBusy}
      onClick={onUpload}
    >
      {isRecorded ? '영상 파일 올리기' : '다시 올리기'}
    </button>
  );

  return (
    <>
      <h2 id="analysis-title" className={styles.title}>
        {attemptNo}회차 영상을 분석하지 못했어요
      </h2>
      <p className={shared.text}>{failText}</p>
      {failedStage !== null && <FailedSteps failedStage={failedStage} />}
      <p className={styles.videoInfo}>
        {videoName}: {attemptNo}회차{videoLength}
      </p>
      <div className={`${shared.actions} ${styles.failActions}`}>
        {isRecorded ? [recordButton, uploadButton] : [uploadButton, recordButton]}
        <button type="button" className={shared.outline} disabled={isBusy} onClick={onHome}>
          제안 홈으로
        </button>
      </div>
    </>
  );
}

// 회차 상태를 처음 받는 동안: 분석 중 본문(제목 · 안내 한 줄 · 진행 막대 · 이용 팁 · 아래 안내)을 같은 자리에 회색으로
function AnalysisSkeleton() {
  return (
    <div className={styles.skeleton} role="status" aria-label="분석 상태를 불러오고 있어요">
      <span className={`${skeleton.bone} ${styles.boneTitle}`} aria-hidden="true" />
      <span className={`${skeleton.bone} ${styles.boneText}`} aria-hidden="true" />
      <span className={`${skeleton.bone} ${styles.boneBar}`} aria-hidden="true" />
      <div className={styles.tip} aria-hidden="true">
        <span className={`${skeleton.bone} ${styles.boneTipIcon}`} />
        <div className={styles.tipBody}>
          <span className={`${skeleton.bone} ${styles.boneTipHead}`} />
          <span className={`${skeleton.bone} ${styles.boneTipLine}`} />
          <span className={`${skeleton.bone} ${styles.boneTipLine} ${styles.boneTipShort}`} />
        </div>
      </div>
      <span className={`${skeleton.bone} ${styles.boneFootnote}`} aria-hidden="true" />
    </div>
  );
}
