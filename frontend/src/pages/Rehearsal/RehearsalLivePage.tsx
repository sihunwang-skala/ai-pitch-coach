// pages/Rehearsal/RehearsalLivePage.tsx — 발표 리허설 · 실시간 발표 (카메라로 녹화하며 발표, 피그마 v4 '실시간 발표')
import { useEffect, useRef, useState } from 'react';
import { useBlocker, useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { watchAnalysis } from '@/lib/analysisWatch';
import {
  beepFor,
  createCountdownBeeper,
  startAfterSilence,
  type CountdownBeeper,
} from '@/lib/countdownBeep';
import { createTimeline } from '@/lib/media';
import { useDeviceCheck } from '@/pages/DeviceCheck/useDeviceCheck';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import {
  getAnalysisRestart,
  isAttemptGone,
  RecordingUploadError,
  useAttemptsQuery,
  useCancelAttemptMutation,
  useRestartAnalysisMutation,
  useSubmitRehearsalMutation,
  type AnalysisRestart,
  type SubmitRehearsalInput,
} from '@/queries/attempts';
import { useProposalQuery } from '@/queries/proposals';
import { formatClock } from '@/utils/duration';
import { parseId } from '@/utils/params';
import { AnalysisDialog } from './components/AnalysisDialog';
import { LiveConfirmDialog } from './components/LiveConfirmDialog';
import { LiveMetrics } from './components/LiveMetrics';
import { ModeBar } from './components/ModeBar';
import { RoundAction } from './components/RoundAction';
import { ExternalAiChoice } from './ExternalAiChoice';
import {
  getLiveControls,
  isCountingDown,
  isTakeAtRisk,
  shouldConfirmRetake,
  shouldWarnBeforeUnload,
} from './liveControls';
import { getNextAttemptNo } from './nextAttemptNo';
import {
  forgetPendingCleanup,
  getCleanupAfterSend,
  getPendingCleanup,
  setPendingCleanup,
} from './pendingCleanup';
import { useCountdown } from './useCountdown';
import { useLiveCaption } from './useLiveCaption';
import { useLiveMetrics } from './useLiveMetrics';
import { useLiveVision } from './useLiveVision';
import { useRecorder, type RecorderState } from './useRecorder';
import shared from './shared.module.css';
import styles from './RehearsalLivePage.module.css';

const DEFAULT_LIMIT_SEC = 15 * 60; // 제안에 발표 시간이 없을 때 쓰는 제한 시간
const COUNTDOWN_SEC = 5; // '발표 시작하기'를 누른 뒤 녹화 전에 세는 시간

const RECORD_CHIP: Record<RecorderState, { tone: 'bad' | 'neutral'; text: string }> = {
  idle: { tone: 'neutral', text: '시작 전' },
  recording: { tone: 'bad', text: '녹화 중' },
  paused: { tone: 'neutral', text: '일시정지' },
  stopped: { tone: 'neutral', text: '녹화 끝' },
};

export function RehearsalLivePage() {
  const [take, setTake] = useState(0);
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return (
    <Live
      key={`${proposalId}-${take}`}
      proposalId={proposalId}
      onNewTake={() => setTake((n) => n + 1)}
    />
  );
}

function Live({ proposalId, onNewTake }: { proposalId: number; onNewTake: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const navigate = useNavigate();
  // 장치 확인과 같은 설정(고른 마이크)으로 카메라·마이크를 켬. 녹화 중에는 장치를 꽂거나 빼도 켜 둔 장치를 바꾸지 않음 (#414)
  const { status, stream, release, inputLost } = useDeviceCheck({ followDevices: false });
  const recorder = useRecorder(stream);
  const [externalAiConsent, setExternalAiConsent] = useState(false);
  const liveCaption = useLiveCaption(proposalId, stream, recorder.state, externalAiConsent); // 녹화 중 음성을 받아쓰기 서버로
  const liveVision = useLiveVision(videoRef, recorder.state); // 녹화 중 카메라 화면에서 시선·몸짓을 감지
  // 위 두 훅이 모은 소리·장면으로 2초마다 오른쪽 실시간 지표를 새로 만듦
  const liveMetrics = useLiveMetrics(recorder.state, {
    audio: liveCaption.snapshot,
    frames: liveVision.frames,
  });
  const submit = useSubmitRehearsalMutation(proposalId);
  const restart = useRestartAnalysisMutation(proposalId); // 영상은 올렸는데 분석 시작이 실패했을 때 시작만 다시
  const cancel = useCancelAttemptMutation(proposalId); // 다시 찍을 때 업로드가 끊겨 남은 회차를 지움
  const { data: attempts } = useAttemptsQuery(proposalId);
  const { data: proposal } = useProposalQuery(proposalId);
  const [uploadRatio, setUploadRatio] = useState(0); // 영상이 올라간 비율 0~1
  const [finishError, setFinishError] = useState<Error | null>(null);
  const [isFinishing, setIsFinishing] = useState(false); // 녹화를 멈추고 마지막 받아쓰기 조각을 보내는 중
  const [hasTake, setHasTake] = useState(false); // 끝낸 녹화본을 들고 있음 (recording.current를 화면에 알림)
  const [isRetakeAsked, setIsRetakeAsked] = useState(false); // '다시 찍기'를 눌러 묻는 창을 띄움 (버릴 녹화가 있을 때)
  // 값이 있으면 분석 중 창을 띄움 (videoSec는 진행 막대의 기준 시간)
  const [analyzing, setAnalyzing] = useState<{ attemptId: number; videoSec: number | null } | null>(
    null,
  );

  const recording = useRef<{ input: SubmitRehearsalInput; videoSec: number } | null>(null);
  const busy = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      recording.current = null;
    };
  }, []);

  // 카메라 영상을 <video>에 연결
  useEffect(() => {
    if (videoRef.current !== null) videoRef.current.srcObject = stream;
  }, [stream]);

  const chip = RECORD_CHIP[recorder.state];
  const isRecording = recorder.state === 'recording';

  // 제한 시간(초)
  const minutes = proposal?.presentationMinutes ?? null;
  const limitSec = minutes === null ? DEFAULT_LIMIT_SEC : minutes * 60;

  const isOverLimit = recorder.elapsedSec > limitSec;
  // 둘 중 하나만 오류를 가짐 (다시 시작할 때 올리기 쪽 오류를 비움)
  const failure = finishError ?? restart.error ?? submit.error;
  const restartInfo = getAnalysisRestart(failure); // 있으면 '분석 다시 시작'

  const progress = Math.min(1, recorder.elapsedSec / limitSec);

  // '발표 시작하기'를 눌러야 5초를 세고, 다 세면 녹화를 시작함 (화면에 들어오자마자 혼자 세지 않음)
  const [isArmed, setIsArmed] = useState(false); // 발표 시작하기를 눌렀는지
  const isCounting = isCountingDown(isArmed, status, recorder.state);
  const countdown = useCountdown(COUNTDOWN_SEC, isCounting, recorder.start);

  // 카운트다운 숫자에 맞춰 '띠' 소리. 소리 장치는 '발표 시작하기'를 누를 때 만듦 (12/4 인서 님)
  const beeperRef = useRef<CountdownBeeper | null>(null);
  // '바로 시작'을 누른 차례. 소리가 멈추길 기다리는 사이 취소하거나 화면을 떠나면 늘려서 그 시작을 무름
  const startTurnRef = useRef(0);
  // '바로 시작'을 눌러 소리를 끄는 중이면 다음 숫자의 소리를 내지 않음
  const isQuietingRef = useRef(false);
  function armCountdown() {
    beeperRef.current ??= createCountdownBeeper();
    isQuietingRef.current = false;
    setIsArmed(true);
  }
  // 기다리지 않고 바로 시작: 울리던 소리가 다 멈춘 것을 확인한 뒤에 녹화를 켬 (#420 지원 님 — 녹화 첫머리에 소리가 남지 않게)
  function startNow() {
    const turn = ++startTurnRef.current;
    isQuietingRef.current = true;
    void startAfterSilence(beeperRef.current, recorder.start, () => turn !== startTurnRef.current);
  }
  function cancelCountdown() {
    startTurnRef.current += 1;
    isQuietingRef.current = false;
    void beeperRef.current?.silence();
    setIsArmed(false);
  }
  useEffect(() => {
    if (!isCounting || isQuietingRef.current) return;
    const tone = beepFor(countdown);
    if (tone !== null) beeperRef.current?.play(tone);
  }, [isCounting, countdown]);
  useEffect(
    () => () => {
      startTurnRef.current += 1;
      beeperRef.current?.close();
      beeperRef.current = null;
    },
    [],
  );
  const cannotUseDevice = status === 'denied' || status === 'unavailable';

  const controlInput = {
    recorderState: recorder.state,
    isCounting,
    isFinishing,
    hasTake,
    isSending: submit.isPending || restart.isPending,
    finishFailed: finishError !== null,
    uploadFailed: failure instanceof RecordingUploadError,
    canRestart: restartInfo !== null || restart.isPending,
  };
  const controls = getLiveControls(controlInput);
  const warnOnUnload = shouldWarnBeforeUnload(controlInput);

  // 녹화 중이거나 끝낸 녹화본을 아직 올리지 않았는데 다른 화면으로 가려 하면 한 번 물음
  // (모드 줄의 영상 올리기, 헤더 메뉴, 제안 바꾸기, 브라우저 뒤로가기 모두)
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      currentLocation.pathname !== nextLocation.pathname &&
      isTakeAtRisk({ ...controlInput, hasTake: recording.current !== null }),
  );

  // 새로고침·탭 닫기는 브라우저가 묻는 창으로 — 올리는 중에도 물음 (서버가 영상 저장을 확인할 때까지)
  useEffect(() => {
    if (!warnOnUnload) return;
    function handleBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = ''; // 예전 브라우저는 이 값이 있어야 물음
    }
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [warnOnUnload]);

  function keepTake(take: { input: SubmitRehearsalInput; videoSec: number } | null) {
    recording.current = take;
    if (mounted.current) setHasTake(take !== null);
  }

  // 다시 찍기: 지금 녹화를 버리고 화면을 새로 그림 (회차는 올릴 때 만들어서 서버에 남는 것이 없음)
  // 업로드가 끊겨 지우지 못한 회차가 있으면 여기서 지우기를 시작함 — 화면을 새로 그려도 끝까지 가고,
  // 그래도 못 지우면 기억해 뒀다가 다음 올리기 때 먼저 지움 (pendingCleanup)
  function handleNewTake() {
    if (busy.current) return;
    const cleanupId = getPendingCleanup(proposalId);
    if (cleanupId !== undefined) {
      cancel.mutateAsync(cleanupId).then(
        () => forgetPendingCleanup(proposalId, cleanupId),
        (error: unknown) => {
          if (isAttemptGone(error)) forgetPendingCleanup(proposalId, cleanupId);
        },
      );
    }
    onNewTake();
  }

  // '다시 찍기' 버튼 — 버릴 녹화(녹화 중·끝낸 녹화본)가 있으면 한 번 묻고, 없으면 바로 새로 찍음
  function handleRetake() {
    if (shouldConfirmRetake(controls)) setIsRetakeAsked(true);
    else handleNewTake();
  }

  // 녹화 중에 카메라·마이크가 끊기면(장치를 뽑음 등) 녹화를 끝내 이미 찍은 부분을 녹화본으로 남김 → 올리기·다시 찍기 (#414 지원 님 2)
  const lostWhileRecording =
    inputLost && (recorder.state === 'recording' || recorder.state === 'paused');
  const [endedByDevice, setEndedByDevice] = useState(false);
  if (lostWhileRecording && !endedByDevice) setEndedByDevice(true);
  useEffect(() => {
    if (lostWhileRecording) void handleFinish();
  });

  // 발표 끝내기: 녹화를 멈추고 녹화본을 만들어 둠 → '이대로 올리기' · '다시 찍기' 중에서 고름
  async function handleFinish() {
    if (busy.current) return;
    busy.current = true;
    setIsFinishing(true);
    try {
      const videoSec = recorder.elapsedSec;
      const video = await recorder.stop();
      const finishingCaption = liveCaption.finish();
      release();
      const live = await finishingCaption;
      if (!mounted.current) return;
      const contentType = video.type.split(';')[0].trim().toLowerCase();
      if (
        video.size === 0 ||
        !['video/mp4', 'video/quicktime', 'video/webm'].includes(contentType)
      ) {
        throw new Error('녹화한 영상을 읽을 수 없어요. 다시 녹화해 주세요.');
      }
      const extension =
        contentType === 'video/mp4' ? 'mp4' : contentType === 'video/quicktime' ? 'mov' : 'webm';
      keepTake({
        videoSec,
        input: {
          source: 'RECORDING',
          externalAiConsent,
          video,
          contentType,
          fileName: `rehearsal.${extension}`,
          timeline: createTimeline(liveVision.finish(), live),
        },
      });
    } catch (error) {
      release();
      keepTake(null);
      if (mounted.current) {
        setFinishError(error instanceof Error ? error : new Error('녹화를 마무리하지 못했어요.'));
      }
    } finally {
      busy.current = false;
      if (mounted.current) setIsFinishing(false);
    }
  }

  // 이대로 올리기 (올리기가 끊겼으면 '녹화본 다시 올리기'로 같은 녹화본을 다시)
  async function handleUpload() {
    const take = recording.current;
    if (busy.current || take === null) return;
    busy.current = true;
    setUploadRatio(0);
    restart.reset();
    try {
      const attempt = await submit.mutateAsync({
        ...take.input,
        cleanupAttemptId: getPendingCleanup(proposalId), // 전에 지우지 못한 회차부터 지움
        onUploadProgress: setUploadRatio,
      });
      setPendingCleanup(proposalId, undefined);
      keepTake(null);
      if (mounted.current) {
        submit.reset();
        if (take.input.externalAiConsent)
          setAnalyzing({ attemptId: attempt.attemptId, videoSec: take.videoSec });
        else navigate(paths.rehearsalUpload(proposalId), { state: { savedRecording: true } });
      }
    } catch (error) {
      setPendingCleanup(proposalId, getCleanupAfterSend(error));
      if (!(error instanceof RecordingUploadError) && getAnalysisRestart(error) === null) {
        keepTake(null);
        if (mounted.current) {
          setFinishError(error instanceof Error ? error : new Error('녹화를 마무리하지 못했어요.'));
          submit.reset();
        }
      }
    } finally {
      busy.current = false;
    }
  }

  // '분석 다시 시작': 남겨 둔 회차·영상으로 분석 시작만 다시 (영상을 다시 올리지 않음)
  async function handleRestart(info: AnalysisRestart) {
    if (busy.current) return;
    busy.current = true;
    submit.reset();
    try {
      const attempt = await restart.mutateAsync(info);
      keepTake(null);
      if (mounted.current) {
        restart.reset();
        if (info.storeOnly)
          navigate(paths.rehearsalUpload(proposalId), { state: { savedRecording: true } });
        else setAnalyzing({ attemptId: attempt.attemptId, videoSec: recorder.elapsedSec });
      }
    } catch (error) {
      // 녹화본을 다시 올려야 하는데 회차를 못 지웠으면 다음 올리기 때 먼저 지움
      if (error instanceof RecordingUploadError) {
        setPendingCleanup(proposalId, getCleanupAfterSend(error));
      }
      if (!(error instanceof RecordingUploadError) && getAnalysisRestart(error) === null) {
        keepTake(null);
        if (mounted.current) {
          setFinishError(error instanceof Error ? error : new Error('분석을 시작하지 못했어요.'));
          restart.reset();
        }
      }
    } finally {
      busy.current = false;
    }
  }

  const isSending = controlInput.isSending;
  const uploadLabel = isFinishing
    ? '마무리 중…'
    : submit.isPending
      ? uploadRatio >= 1
        ? externalAiConsent
          ? '분석 준비 중…'
          : '저장 중…'
        : `올리는 중… ${Math.round(uploadRatio * 100)}%`
      : '이대로 올리기';

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="발표 리허설"
      subtitle="실시간으로 발표하거나, 찍어 둔 영상을 올려 주세요."
    >
      <div className={styles.page}>
        <ModeBar
          proposalId={proposalId}
          mode="live"
          attemptLabel="회차"
          attemptNo={attempts === undefined ? null : getNextAttemptNo(attempts)}
        />

        <ExternalAiChoice
          checked={externalAiConsent}
          onChange={setExternalAiConsent}
          disabled={recorder.state !== 'idle' || isCounting}
        />
        <div className={styles.row}>
          <section className={styles.live}>
            <div className={styles.preview}>
              <video ref={videoRef} className={styles.video} autoPlay muted playsInline />

              <span className={`${shared.chip} ${shared[chip.tone]} ${styles.recordChip}`}>
                {chip.text}
              </span>

              {cannotUseDevice && (
                <div className={styles.blocked}>
                  <p>카메라와 마이크를 쓸 수 없어요.</p>
                  <button
                    type="button"
                    className={shared.outline}
                    onClick={() => navigate(paths.rehearsal(proposalId))}
                  >
                    장치 확인으로 돌아가기
                  </button>
                </div>
              )}

              {isCounting && countdown > 0 && (
                <p className={styles.countdown} role="timer" aria-live="polite">
                  {countdown}
                </p>
              )}

              <div className={`${styles.timeBox} ${isOverLimit ? styles.over : ''}`}>
                {isOverLimit && (
                  <span className={`${shared.chip} ${shared.bad} ${styles.overChip}`}>
                    제한 시간을 넘었어요
                  </span>
                )}
                <p className={styles.time}>
                  <strong>{formatClock(recorder.elapsedSec)}</strong>
                  <span>/ {formatClock(limitSec)}</span>
                </p>
                <span className={styles.progress} aria-hidden="true">
                  <span className={styles.progressFill} style={{ width: `${progress * 100}%` }} />
                </span>
              </div>
            </div>

            {endedByDevice && (
              <p className={shared.error} role="alert">
                카메라나 마이크 연결이 끊겨 녹화를 끝냈어요.
              </p>
            )}
            {failure !== null && (
              <p className={shared.error} role="alert">
                {failure.message}
              </p>
            )}

            {controls === 'start' || controls === 'counting' ? (
              <div className={`${shared.actions} ${styles.actions}`}>
                {controls === 'counting' ? (
                  <>
                    {/* 세는 중: 그만두거나, 기다리지 않고 바로 시작 */}
                    <button type="button" className={shared.outline} onClick={cancelCountdown}>
                      취소
                    </button>
                    <button type="button" className={shared.primary} onClick={startNow}>
                      바로 시작
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    className={shared.primary}
                    disabled={status !== 'ready'}
                    onClick={armCountdown}
                  >
                    발표 시작하기
                  </button>
                )}
              </div>
            ) : (
              // 녹화를 시작한 뒤 — 질의응답 연습 화면처럼 가운데 동그란 그림 버튼, 오른쪽 끝에 작은 버튼
              <div className={styles.controls}>
                <div className={styles.controlsMain}>
                  {controls === 'recording' && (
                    <>
                      <RoundAction
                        icon={recorder.state === 'paused' ? 'play' : 'pause'}
                        label={recorder.state === 'paused' ? '이어서 하기' : '일시정지'}
                        onClick={recorder.togglePause}
                      />
                      <RoundAction icon="stop" label="발표 끝내기" onClick={handleFinish} />
                    </>
                  )}

                  {(controls === 'review' || controls === 'retry') && (
                    <>
                      <RoundAction
                        icon="retake"
                        label="다시 찍기"
                        tone="soft"
                        disabled={isFinishing || isSending}
                        onClick={handleRetake}
                      />
                      <RoundAction
                        icon="upload"
                        label={controls === 'retry' ? '녹화본 다시 올리기' : uploadLabel}
                        disabled={isFinishing || isSending}
                        onClick={handleUpload}
                      />
                    </>
                  )}

                  {controls === 'restart' && (
                    <RoundAction
                      icon="play"
                      label={
                        restartInfo?.storeOnly
                          ? '저장 다시 시도'
                          : restart.isPending
                            ? '분석 준비 중…'
                            : '분석 다시 시작'
                      }
                      disabled={restart.isPending}
                      onClick={() => restartInfo !== null && handleRestart(restartInfo)}
                    />
                  )}

                  {(controls === 'failed' || controls === 'done') && (
                    <RoundAction icon="retake" label="다시 찍기" onClick={handleRetake} />
                  )}
                </div>

                <div className={styles.controlsEnd}>
                  {controls === 'recording' && (
                    <RoundAction
                      icon="retake"
                      label="다시 찍기"
                      tone="soft"
                      size="small"
                      onClick={handleRetake}
                    />
                  )}
                </div>
              </div>
            )}
          </section>

          <LiveMetrics metrics={liveMetrics} isMeasuring={isRecording} />
        </div>
      </div>

      {/* 버릴 녹화가 있을 때 '다시 찍기' — 잘못 눌러 녹화를 잃지 않게 한 번 물음 */}
      {isRetakeAsked && shouldConfirmRetake(controls) && (
        <LiveConfirmDialog
          title="지금 녹화를 버리고 다시 찍을까요?"
          confirmLabel="다시 찍기"
          onConfirm={handleNewTake}
          onCancel={() => setIsRetakeAsked(false)}
        />
      )}

      {blocker.state === 'blocked' && (
        <LiveConfirmDialog
          title="녹화를 버리고 나갈까요?"
          confirmLabel="나가기"
          onConfirm={() => blocker.proceed()}
          onCancel={() => blocker.reset()}
        />
      )}

      {analyzing !== null && (
        <AnalysisDialog
          proposalId={proposalId}
          attemptId={analyzing.attemptId}
          videoSec={analyzing.videoSec}
          source="RECORDING"
          onClose={(stillAnalyzing) => {
            // 아직 분석 중인데 닫았으면 계속 지켜봄 — 끝나면 헤더의 알림(종)에 뜸
            if (stillAnalyzing) watchAnalysis(proposalId, analyzing.attemptId, 'RECORDING');
            setAnalyzing(null);
          }}
        />
      )}
    </PageHero>
  );
}
